"""Who answers when the policy says "ask".

TerminalApprover asks a person at the terminal. The proxy's own stdin and
stdout carry the MCP messages, so it talks to the terminal through /dev/tty.

ScriptedApprover reads fixed answers from a YAML file. The demo uses it so a
run needs nobody at the keyboard, and the console and README say so.
"""
from __future__ import annotations

import json
from pathlib import Path

import yaml


class TerminalApprover:
    label = "a person at the terminal"

    def __init__(self, tty="/dev/tty"):
        self.tty = tty

    def approve(self, user, tool, args, reason):
        with open(self.tty, "r+") as t:
            t.write(f"\n[permission proxy] {user} wants {tool} {json.dumps(args)}\n  ({reason})\n  allow? [y/N] ")
            t.flush()
            answer = t.readline().strip().lower()
        ok = answer in ("y", "yes")
        return ok, "yes at the terminal" if ok else "no at the terminal"


class ScriptedApprover:
    """Answers from a YAML file. Each answer matches on user, tool and an
    optional argument (path or to). The first match wins; otherwise the
    default answer, which is no unless the file says otherwise."""

    label = "scripted answers file"

    def __init__(self, path):
        cfg = yaml.safe_load(Path(path).read_text()) or {}
        self.default = bool(cfg.get("default", False))
        self.answers = cfg.get("answers", [])

    def approve(self, user, tool, args, reason):
        args = args or {}
        for a in self.answers:
            if a.get("user", user) != user or a.get("tool", tool) != tool:
                continue
            if "path" in a and not str(args.get("path", "")).startswith(a["path"]):
                continue
            if "to" in a and str(args.get("to", "")).lower() != a["to"].lower():
                continue
            ok = bool(a.get("answer"))
            return ok, f"scripted {'yes' if ok else 'no'}: {a.get('note', '')}".rstrip(": ")
        return self.default, f"scripted default {'yes' if self.default else 'no'}"
