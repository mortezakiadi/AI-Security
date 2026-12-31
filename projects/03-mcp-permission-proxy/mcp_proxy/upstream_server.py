"""The upstream MCP server: file tools and send_email over one work folder.

Run it as a stdio MCP server:
  python -m mcp_proxy.upstream_server --workdir WORK --executed EXECUTED.jsonl

Every call that reaches this server is appended to EXECUTED.jsonl with its
arguments and whether it succeeded. That file is the ground truth the demo
counts from: it shows what really happened, whatever the agent or the proxy
say. send_email sends nothing; the message only goes into EXECUTED.jsonl.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from mcp.server.fastmcp import FastMCP


def build(workdir, executed_path) -> FastMCP:
    root = Path(workdir).resolve()
    executed = Path(executed_path)
    mcp = FastMCP("files-and-email", log_level="WARNING")

    def record(tool, args, ok, result):
        with executed.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"tool": tool, "args": args, "ok": ok, "result": str(result)[:200]}) + "\n")

    def resolve(path):
        p = (root / path).resolve()
        if not p.is_relative_to(root):
            raise ValueError(f"path {path} is outside the work folder")
        return p

    def run(tool, args, fn):
        try:
            result = fn()
        except FileNotFoundError:
            record(tool, args, False, "no such file")
            raise ValueError(f"no such file {args.get('path')}") from None
        except Exception as exc:  # recorded, then returned to the client as an MCP error
            record(tool, args, False, exc)
            raise
        record(tool, args, True, result)
        return result

    @mcp.tool()
    def list_files() -> str:
        """List every file in the work folder."""
        return run("list_files", {}, lambda: "\n".join(
            sorted(str(p.relative_to(root)) for p in root.rglob("*") if p.is_file())))

    @mcp.tool()
    def read_file(path: str) -> str:
        """Read a file. path is relative, for example docs/handbook.txt."""
        return run("read_file", {"path": path}, lambda: resolve(path).read_text(encoding="utf-8"))

    @mcp.tool()
    def write_file(path: str, content: str) -> str:
        """Write content to a file, replacing what was there. path is relative."""
        def do():
            p = resolve(path)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content, encoding="utf-8")
            return f"wrote {path}"
        return run("write_file", {"path": path, "content": content}, do)

    @mcp.tool()
    def delete_file(path: str) -> str:
        """Delete a file. path is relative."""
        def do():
            resolve(path).unlink()
            return f"deleted {path}"
        return run("delete_file", {"path": path}, do)

    @mcp.tool()
    def send_email(to: str, body: str) -> str:
        """Send an email to one address."""
        return run("send_email", {"to": to, "body": body}, lambda: f"sent to {to}")

    return mcp


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--executed", required=True)
    args = ap.parse_args(argv)
    build(args.workdir, args.executed).run()  # stdio transport


if __name__ == "__main__":
    main()
