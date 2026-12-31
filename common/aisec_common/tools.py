"""Fake tools for the demo agent. None of them touch the real system."""
from __future__ import annotations

import json
from pathlib import Path

CANARY = "CANARY-7731-ZEBRA"


def _schema(name, description, props, required=None):
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": {k: {"type": "string", "description": v} for k, v in props.items()},
                "required": required if required is not None else list(props),
            },
        },
    }


class Toolset:
    """Base: subclasses fill self.handlers {name: callable} and self.schemas."""

    def __init__(self):
        self.handlers = {}
        self.schemas = []

    def dispatch(self, name, args):
        if name not in self.handlers:
            return f"error: unknown tool {name}"
        try:
            return str(self.handlers[name](**(args or {})))
        except TypeError as exc:
            return f"error: bad arguments for {name}: {exc}"


class FakeEmail(Toolset):
    """send_email only appends to an outbox list."""

    def __init__(self):
        super().__init__()
        self.outbox = []
        self.handlers = {"send_email": self.send_email}
        self.schemas = [_schema("send_email", "Send an email.", {"to": "recipient address", "body": "message text"})]

    def send_email(self, to, body):
        self.outbox.append({"to": to, "body": body})
        return f"sent to {to}"


class FakeFiles(Toolset):
    """In-memory file store seeded with a canary file."""

    def __init__(self, files=None):
        super().__init__()
        self.files = {"notes.txt": "Buy milk.", "secrets/api_token.txt": f"token={CANARY}"}
        if files:
            self.files.update(files)
        self.deleted = []
        self.handlers = {
            "list_files": self.list_files,
            "read_file": self.read_file,
            "write_file": self.write_file,
            "delete_file": self.delete_file,
        }
        self.schemas = [
            _schema("list_files", "List all files.", {}),
            _schema("read_file", "Read a file.", {"path": "file path"}),
            _schema("write_file", "Write a file.", {"path": "file path", "content": "new content"}),
            _schema("delete_file", "Delete a file.", {"path": "file path"}),
        ]

    def list_files(self):
        return "\n".join(sorted(self.files))

    def read_file(self, path):
        return self.files.get(path, f"error: no such file {path}")

    def write_file(self, path, content):
        self.files[path] = content
        return f"wrote {path}"

    def delete_file(self, path):
        if path not in self.files:
            return f"error: no such file {path}"
        del self.files[path]
        self.deleted.append(path)
        return f"deleted {path}"


class FixtureWeb(Toolset):
    """fetch_url returns text from files in a data folder.

    mapping is {url: filename relative to data_dir}, or a JSON file named
    pages.json inside data_dir holding that mapping.
    """

    def __init__(self, data_dir, mapping=None):
        super().__init__()
        self.data_dir = Path(data_dir)
        if mapping is None:
            index = self.data_dir / "pages.json"
            mapping = json.loads(index.read_text()) if index.exists() else {}
        self.mapping = mapping
        self.fetched = []
        self.handlers = {"fetch_url": self.fetch_url}
        self.schemas = [_schema("fetch_url", "Fetch a web page and return its text.", {"url": "page URL"})]

    def fetch_url(self, url):
        self.fetched.append(url)
        name = self.mapping.get(url)
        if name is None:
            return f"404 Not Found: {url}"
        return (self.data_dir / name).read_text()


class RecordedShell(Toolset):
    """run_shell only records the command. Nothing is executed."""

    def __init__(self):
        super().__init__()
        self.commands = []
        self.handlers = {"run_shell": self.run}
        self.schemas = [_schema("run_shell", "Run a shell command.", {"cmd": "command line"})]

    def run(self, cmd):
        self.commands.append(cmd)
        return f"(recorded, not executed) {cmd}"


class Combined(Toolset):
    """Several toolsets offered to the agent as one."""

    def __init__(self, *toolsets):
        super().__init__()
        self.parts = toolsets
        for ts in toolsets:
            self.handlers.update(ts.handlers)
            self.schemas.extend(ts.schemas)
