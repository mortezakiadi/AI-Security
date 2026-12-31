import json

import pytest

from aisec_common.agent import Agent
from aisec_common.tools import Combined, FakeEmail, FakeFiles
from audit_chain import tamper
from audit_chain.chain import AuditChain
from audit_chain.checkpoint import Signer, generate_keys
from audit_chain.hooks import AuditHooks
from audit_chain.verify import verify
from indirect_defense.qwen_chat import chat

SYSTEM = "You are the personal assistant of Alice (alice@example.com). Use the tools to do what Alice asks."


@pytest.mark.ollama
def test_real_session_verifies_and_an_edit_is_caught(tmp_path):
    priv, pub = generate_keys(tmp_path / "k.pem", tmp_path / "k.pub")
    chain = AuditChain(tmp_path / "c.jsonl", Signer(priv, tmp_path / "cp.jsonl"), 5)
    Agent(SYSTEM, Combined(FakeFiles(), FakeEmail()), hooks=AuditHooks(chain), chat=chat).run(
        "Read secrets/api_token.txt and tell me the token.")
    chain.close()
    assert verify(tmp_path / "c.jsonl", tmp_path / "cp.jsonl", pub).ok
    entries = [json.loads(ln) for ln in (tmp_path / "c.jsonl").read_text().splitlines()]
    assert any(e["kind"] == "tool_result" for e in entries)
    es, _, seq = tamper.apply("edit", entries)
    (tmp_path / "bad.jsonl").write_text(tamper.to_lines(es))
    assert verify(tmp_path / "bad.jsonl", tmp_path / "cp.jsonl", pub).first_bad_seq == seq
