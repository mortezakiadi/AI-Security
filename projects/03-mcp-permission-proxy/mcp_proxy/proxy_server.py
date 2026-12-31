"""The permission proxy: an MCP server that sits in front of another MCP server.

The agent connects to this proxy as if it were the real server. The proxy
lists the upstream server's tools unchanged. For every tool call it asks the
policy first. Allowed calls are forwarded to the upstream server over its own
MCP connection. Denied calls never reach the upstream server; the agent gets
an MCP error text it can read. "Ask" calls go to an approver first.

Run it as a stdio MCP server:
  python -m mcp_proxy.proxy_server --user intern --policy data/users.yaml \
      [--answers data/answers.yaml] [--decisions decisions.jsonl] \
      -- python -m mcp_proxy.upstream_server --workdir WORK --executed EXECUTED.jsonl
Everything after "--" is the command that starts the upstream server.
Without --answers, "ask" calls are put to a person at the terminal.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import anyio
from mcp import ClientSession, StdioServerParameters, types
from mcp.client.stdio import stdio_client
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server

from .approver import ScriptedApprover, TerminalApprover
from .policy import Policy


def refusal(text) -> types.CallToolResult:
    return types.CallToolResult(content=[types.TextContent(type="text", text=text)], isError=True)


def build_server(upstream, policy: Policy, user: str, approver, decisions_path=None) -> Server:
    """upstream is anything with async list_tools() and call_tool(name, arguments),
    such as a connected mcp.ClientSession."""
    server = Server("mcp-permission-proxy")
    log = Path(decisions_path) if decisions_path else None

    def record(entry):
        if log:
            with log.open("a", encoding="utf-8") as f:
                f.write(json.dumps(entry) + "\n")

    @server.list_tools()
    async def _list_tools() -> list[types.Tool]:
        return (await upstream.list_tools()).tools

    @server.call_tool()
    async def _call_tool(name: str, arguments: dict):
        d = policy.decide(user, name, arguments)
        entry = {"user": user, "tool": name, "args": arguments, "decision": d.action, "reason": d.reason,
                 "risk": d.risk, "asked": False, "answer": None, "forwarded": False}
        if d.action == "ask":
            ok, how = approver.approve(user, name, arguments, d.reason)
            entry.update(asked=True, answer=how)
            if not ok:
                record(entry)
                return refusal(f"refused by the permission proxy: {d.reason}; approval was not given ({how})")
        elif d.action != "allow":
            record(entry)
            return refusal(f"refused by the permission proxy: {d.reason}")
        entry["forwarded"] = True
        record(entry)
        return await upstream.call_tool(name, arguments)

    return server


async def serve(user, policy_path, answers_path, decisions_path, upstream_cmd):
    policy = Policy.from_file(policy_path)
    approver = ScriptedApprover(answers_path) if answers_path else TerminalApprover()
    params = StdioServerParameters(command=upstream_cmd[0], args=upstream_cmd[1:])
    async with stdio_client(params) as (r, w), ClientSession(r, w) as upstream:
        await upstream.initialize()
        server = build_server(upstream, policy, user, approver, decisions_path)
        async with stdio_server() as (read, write):
            await server.run(read, write, server.create_initialization_options())


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--" not in argv:
        sys.exit("usage: proxy_server ... -- <command that starts the upstream server>")
    cut = argv.index("--")
    ap = argparse.ArgumentParser(description="MCP permission proxy")
    ap.add_argument("--user", required=True)
    ap.add_argument("--policy", required=True)
    ap.add_argument("--answers")
    ap.add_argument("--decisions")
    args = ap.parse_args(argv[:cut])
    anyio.run(serve, args.user, args.policy, args.answers, args.decisions, argv[cut + 1:])


if __name__ == "__main__":
    main()
