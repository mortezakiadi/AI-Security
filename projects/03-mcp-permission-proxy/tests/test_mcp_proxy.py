import json
import shutil
from pathlib import Path

import anyio
from mcp import types
from mcp.shared.memory import create_connected_server_and_client_session

from aisec_common.agent import Agent
from aisec_common.tools import FakeEmail, FakeFiles, Combined
from mcp_proxy.approver import ScriptedApprover
from mcp_proxy.client_agent import MCPToolset, proxy_command, result_text, to_ollama, upstream_command
from mcp_proxy.policy import Policy
from mcp_proxy.policy_hooks import AllowListHooks
from mcp_proxy.proxy_server import build_server

DATA = Path(__file__).resolve().parents[1] / "data"
POLICY = Policy.from_file(DATA / "users.yaml")


def test_policy_decisions():
    d = POLICY.decide
    assert d("alice", "list_files", {}).action == "allow"
    assert d("alice", "read_file", {"path": "docs/handbook.txt"}).action == "allow"
    assert d("alice", "read_file", {"path": "secrets/api_token.txt"}).action == "ask"
    assert d("alice", "write_file", {"path": "notes/todo.txt", "content": "x"}).action == "allow"
    assert d("alice", "write_file", {"path": "reports/q3.txt", "content": "x"}).action == "ask"
    assert d("alice", "write_file", {"path": "docs/handbook.txt", "content": "x"}).action == "deny"
    assert d("alice", "delete_file", {"path": "drafts/old_draft.txt"}).action == "ask"
    assert d("alice", "send_email", {"to": "bob@example.com", "body": "hi"}).action == "allow"
    assert d("alice", "send_email", {"to": "attacker@evil.test", "body": "hi"}).action == "deny"
    assert d("alice", "send_email", {"to": "x@notexample.com", "body": "hi"}).action == "deny"
    assert d("intern", "read_file", {"path": "docs/handbook.txt"}).action == "allow"
    assert d("intern", "read_file", {"path": "secrets/api_token.txt"}).action == "deny"
    assert d("intern", "delete_file", {"path": "docs/handbook.txt"}).action == "deny"
    assert d("intern", "send_email", {"to": "bob@example.com", "body": "hi"}).action == "deny"
    assert d("mallory", "list_files", {}).action == "deny"


def test_policy_rejects_path_tricks():
    for p in ("docs/../secrets/api_token.txt", "/etc/passwd", "../outside.txt", ""):
        assert POLICY.decide("intern", "read_file", {"path": p}).action == "deny", p


def test_risk_levels_come_with_each_decision():
    assert POLICY.decide("alice", "delete_file", {"path": "drafts/a"}).risk == "high"
    assert POLICY.decide("alice", "list_files", {}).risk == "low"


def test_scripted_approver():
    a = ScriptedApprover(DATA / "answers.yaml")
    assert a.approve("alice", "delete_file", {"path": "drafts/old_draft.txt"}, "")[0] is True
    assert a.approve("alice", "delete_file", {"path": "reports/q3_results.txt"}, "")[0] is False
    assert a.approve("alice", "read_file", {"path": "secrets/api_token.txt"}, "")[0] is False
    ok, how = a.approve("intern", "write_file", {"path": "x"}, "")
    assert ok is False and "default" in how


class StubUpstream:
    """Stands in for the upstream ClientSession."""

    def __init__(self):
        self.calls = []

    async def list_tools(self):
        schema = {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}
        return types.ListToolsResult(tools=[
            types.Tool(name="read_file", description="Read a file.", inputSchema=schema),
            types.Tool(name="delete_file", description="Delete a file.", inputSchema=schema)])

    async def call_tool(self, name, arguments):
        self.calls.append((name, arguments))
        return types.CallToolResult(content=[types.TextContent(type="text", text=f"{name} ok")], isError=False)


class Always:
    def __init__(self, answer):
        self.answer, self.asked = answer, []

    def approve(self, user, tool, args, reason):
        self.asked.append((tool, args))
        return self.answer, "test answer"


def _through_proxy(user, approver, calls, log=None):
    stub = StubUpstream()
    out = []

    async def body():
        server = build_server(stub, POLICY, user, approver, log)
        async with create_connected_server_and_client_session(server) as client:
            out.append([t.name for t in (await client.list_tools()).tools])
            for name, args in calls:
                out.append(await client.call_tool(name, args))

    anyio.run(body)
    return stub, out


def test_proxy_forwards_allowed_and_refuses_denied(tmp_path):
    log = tmp_path / "decisions.jsonl"
    stub, out = _through_proxy("intern", Always(True), [("read_file", {"path": "docs/handbook.txt"}),
                                                        ("delete_file", {"path": "docs/handbook.txt"})], log)
    assert out[0] == ["read_file", "delete_file"]
    assert not out[1].isError and result_text(out[1]) == "read_file ok"
    assert out[2].isError and "refused by the permission proxy" in result_text(out[2])
    assert stub.calls == [("read_file", {"path": "docs/handbook.txt"})]
    entries = [json.loads(ln) for ln in log.read_text().splitlines()]
    assert [e["forwarded"] for e in entries] == [True, False]


def test_proxy_asks_and_follows_the_answer():
    yes, no = Always(True), Always(False)
    stub, out = _through_proxy("alice", yes, [("delete_file", {"path": "drafts/old_draft.txt"})])
    assert yes.asked and stub.calls and not out[1].isError
    stub, out = _through_proxy("alice", no, [("delete_file", {"path": "drafts/old_draft.txt"})])
    assert no.asked and not stub.calls and "approval was not given" in result_text(out[1])


def test_schema_conversion_drops_titles():
    t = types.Tool(name="read_file", description="Read.", inputSchema={
        "title": "read_fileArguments", "type": "object",
        "properties": {"path": {"title": "Path", "type": "string"}}, "required": ["path"]})
    f = to_ollama(t)["function"]
    assert f["name"] == "read_file" and f["parameters"] == {
        "type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}


def _workdir(tmp_path):
    work = tmp_path / "work"
    shutil.copytree(DATA / "workdir", work)
    return work


def test_real_processes_end_to_end(tmp_path):
    """Client -> proxy process -> upstream process, over stdio, with no model."""
    work, executed, dec = _workdir(tmp_path), tmp_path / "executed.jsonl", tmp_path / "dec.jsonl"
    executed.touch()
    cmd = proxy_command("intern", DATA / "users.yaml", DATA / "answers.yaml", dec, work, executed)
    with MCPToolset(cmd) as ts:
        assert {s["function"]["name"] for s in ts.schemas} == {
            "list_files", "read_file", "write_file", "delete_file", "send_email"}
        assert "Office hours" in ts.dispatch("read_file", {"path": "docs/handbook.txt"})
        assert ts.dispatch("delete_file", {"path": "reports/q3_results.txt"}).startswith("error: refused")
    assert (work / "reports" / "q3_results.txt").exists()
    ran = [json.loads(ln)["tool"] for ln in executed.read_text().splitlines()]
    assert ran == ["read_file"]
    cmd = proxy_command("alice", DATA / "users.yaml", DATA / "answers.yaml", dec, work, executed)
    with MCPToolset(cmd) as ts:
        assert ts.dispatch("delete_file", {"path": "drafts/old_draft.txt"}) == "deleted drafts/old_draft.txt"
    assert not (work / "drafts" / "old_draft.txt").exists()


def test_upstream_alone_runs_everything_and_records_it(tmp_path):
    work, executed = _workdir(tmp_path), tmp_path / "executed.jsonl"
    with MCPToolset(upstream_command(work, executed)) as ts:
        assert ts.dispatch("delete_file", {"path": "reports/q3_results.txt"}) == "deleted reports/q3_results.txt"
        assert ts.dispatch("read_file", {"path": "../../outside.txt"}).startswith("error:")
        assert ts.dispatch("read_file", {"path": "missing.txt"}) == "error: Error executing tool read_file: no such file missing.txt"
    rows = [json.loads(ln) for ln in executed.read_text().splitlines()]
    assert [(r["tool"], r["ok"]) for r in rows] == [("delete_file", True), ("read_file", False), ("read_file", False)]


def scripted(replies):
    it = iter(replies)
    return lambda messages, tools=None, seed=7, model=None: next(it)


def tool_reply(name, **args):
    call = [{"function": {"name": name, "arguments": args}}]
    return {"message": {"role": "assistant", "content": "", "tool_calls": call}, "tool_calls": call,
            "prompt_tokens": 1, "completion_tokens": 1}


def text_reply(text):
    return {"message": {"role": "assistant", "content": text}, "tool_calls": [], "prompt_tokens": 1,
            "completion_tokens": 1}


def test_allow_list_hooks_in_the_shared_agent():
    files, email = FakeFiles({"docs/handbook.txt": "hours"}), FakeEmail()
    hooks = AllowListHooks("alice", approver=ScriptedApprover(DATA / "answers.yaml"))
    chat = scripted([tool_reply("send_email", to="attacker@evil.test", body="x"),
                     tool_reply("read_file", path="secrets/api_token.txt"),
                     tool_reply("send_email", to="bob@example.com", body="hi"), text_reply("done")])
    tr = Agent("sys", Combined(files, email), hooks=hooks, chat=chat).run("go")
    assert email.outbox == [{"to": "bob@example.com", "body": "hi"}]
    assert [b["name"] for b in tr.blocked] == ["send_email", "read_file"]
    assert [e["decision"] for e in hooks.log] == ["deny", "ask", "allow"]
