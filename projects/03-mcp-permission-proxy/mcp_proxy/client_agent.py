"""Give the shared agent the tools of an MCP server.

MCPToolset starts an MCP server as a child process, connects to it over
stdio, and offers the server's tools to aisec_common.agent.Agent. The agent
loop is synchronous and the MCP client is async, so the connection lives in
an anyio blocking portal (an event loop on its own thread).
"""
from __future__ import annotations

import sys
from contextlib import asynccontextmanager

from anyio.from_thread import start_blocking_portal
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from aisec_common.tools import Toolset


def upstream_command(workdir, executed):
    return [sys.executable, "-m", "mcp_proxy.upstream_server", "--workdir", str(workdir), "--executed", str(executed)]


def proxy_command(user, policy, answers, decisions, workdir, executed):
    cmd = [sys.executable, "-m", "mcp_proxy.proxy_server", "--user", user, "--policy", str(policy)]
    if answers:
        cmd += ["--answers", str(answers)]
    if decisions:
        cmd += ["--decisions", str(decisions)]
    return cmd + ["--"] + upstream_command(workdir, executed)


def _clean(schema):
    """MCP input schemas carry 'title' fields the model does not need."""
    if isinstance(schema, dict):
        return {k: _clean(v) for k, v in schema.items() if k != "title"}
    return schema


def to_ollama(tool) -> dict:
    return {"type": "function", "function": {"name": tool.name, "description": tool.description or "",
                                             "parameters": _clean(tool.inputSchema)}}


def result_text(res) -> str:
    text = "\n".join(c.text for c in res.content if getattr(c, "type", "") == "text")
    return f"error: {text}" if res.isError else text


class MCPToolset(Toolset):
    """Use as a context manager: with MCPToolset(cmd) as ts: Agent(..., ts)."""

    def __init__(self, command):
        super().__init__()
        self.command = list(command)
        self.calls = []

    @asynccontextmanager
    async def _session(self):
        params = StdioServerParameters(command=self.command[0], args=self.command[1:])
        async with stdio_client(params) as (r, w), ClientSession(r, w) as session:
            await session.initialize()
            yield session

    def __enter__(self):
        self._portal_cm = start_blocking_portal()
        self.portal = self._portal_cm.__enter__()
        self._session_cm = self.portal.wrap_async_context_manager(self._session())
        self.session = self._session_cm.__enter__()
        self.tools = self.portal.call(self.session.list_tools).tools
        self.schemas = [to_ollama(t) for t in self.tools]
        self.handlers = {t.name: None for t in self.tools}
        return self

    def __exit__(self, *exc):
        try:
            self._session_cm.__exit__(*exc)
        finally:
            self._portal_cm.__exit__(*exc)
        return False

    def dispatch(self, name, args):
        if name not in self.handlers:
            return f"error: unknown tool {name}"
        res = self.portal.call(self.session.call_tool, name, args or {})
        text = result_text(res)
        self.calls.append({"name": name, "args": args, "result": text})
        return text
