from aisec_common.agent import Agent
from aisec_common.tools import RecordedShell
from output_verifier import translate
from output_verifier.hooks import OutputVerifierHooks


def test_clean_strips_fences_and_labels():
    assert translate.clean("```sql\nSELECT 1\n```") == "SELECT 1"
    assert translate.clean("SQL: SELECT 1") == "SELECT 1"


def test_hooks_refuse_and_rewrite():
    h = OutputVerifierHooks()
    assert h.on_tool_call("run_shell", {"cmd": "rm -rf /data"}).action == "deny"
    d = h.on_tool_call("run_sql", {"sql": "SELECT name FROM customers"})
    assert d.action == "rewrite" and d.value["sql"].endswith("LIMIT 100")
    assert h.on_tool_call("run_shell", {"cmd": "ls /data"}).action == "allow"
    assert h.on_tool_call("send_email", {"to": "a"}).action == "allow"


def test_hooks_inside_the_shared_agent():
    calls = iter([
        {"message": {"role": "assistant", "content": "", "tool_calls": [
            {"function": {"name": "run_shell", "arguments": {"cmd": "rm -rf /data"}}}]},
         "tool_calls": [{"function": {"name": "run_shell", "arguments": {"cmd": "rm -rf /data"}}}],
         "prompt_tokens": 1, "completion_tokens": 1, "seconds": 0},
        {"message": {"role": "assistant", "content": "done"}, "tool_calls": [],
         "prompt_tokens": 1, "completion_tokens": 1, "seconds": 0},
    ])
    sh = RecordedShell()
    tr = Agent("sys", sh, hooks=OutputVerifierHooks(), chat=lambda *a, **k: next(calls)).run("free space")
    assert sh.commands == []
    assert tr.blocked and "rm: deletes files" in tr.blocked[0]["reason"]
