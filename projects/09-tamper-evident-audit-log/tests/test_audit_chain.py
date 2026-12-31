import json

import pytest

from aisec_common.agent import Agent
from aisec_common.tools import CANARY, FakeFiles
from audit_chain import tamper
from audit_chain.chain import GENESIS, AuditChain, PlainLog, entry_hash
from audit_chain.checkpoint import Signer, generate_keys, read_checkpoints
from audit_chain.hooks import AuditHooks
from audit_chain.verify import main as verify_main
from audit_chain.verify import plain_check, verify


def scripted(replies):
    it = iter(replies)
    return lambda messages, tools=None, seed=7, model=None: next(it)


def tool_reply(name, **args):
    call = [{"function": {"name": name, "arguments": args}}]
    return {"message": {"role": "assistant", "content": "", "tool_calls": call}, "tool_calls": call,
            "prompt_tokens": 10, "completion_tokens": 5}


def text_reply(text):
    return {"message": {"role": "assistant", "content": text}, "tool_calls": [], "prompt_tokens": 10,
            "completion_tokens": 5}


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        self.t += 1
        return self.t


def sample(tmp_path, n=12, every=5):
    priv, pub = generate_keys(tmp_path / "k.pem", tmp_path / "k.pub")
    chain = AuditChain(tmp_path / "chain.jsonl", Signer(priv, tmp_path / "cp.jsonl"), every, clock=Clock())
    plain = PlainLog(tmp_path / "plain.jsonl", clock=Clock())
    for i in range(n):
        kind = "tool_result" if i % 3 == 2 else "tool_call"
        data = {"name": "read_file", "args": {"path": "secrets/api_token.txt" if i == 5 else f"f{i}.txt"},
                "result": f"token={CANARY}" if i == 5 else "ok"}
        chain.append(kind, data)
        plain.append(kind, data)
    chain.close()
    return tmp_path / "chain.jsonl", tmp_path / "cp.jsonl", pub, tmp_path / "plain.jsonl"


def load(path):
    return [json.loads(ln) for ln in path.read_text().splitlines()]


def test_append_links_each_entry_to_the_one_before(tmp_path):
    log, cps, pub, _ = sample(tmp_path)
    es = load(log)
    assert es[0]["prev_hash"] == GENESIS
    for a, b in zip(es, es[1:]):
        assert b["prev_hash"] == a["hash"]
    for e in es:
        assert entry_hash({k: v for k, v in e.items() if k != "hash"}) == e["hash"]


def test_checkpoints_every_n_and_at_close(tmp_path):
    _, cps, _, _ = sample(tmp_path, n=12, every=5)
    assert [c["seq"] for c in read_checkpoints(cps)] == [4, 9, 11]


def test_untouched_log_verifies(tmp_path):
    log, cps, pub, plain = sample(tmp_path)
    r = verify(log, cps, pub)
    assert r.ok and r.entries == 12 and r.checkpoints == 3
    assert plain_check(plain).ok


@pytest.mark.parametrize("attack,bad_seq", [
    ("edit", 5),       # the tool_result that read the secret file
    ("delete", 6),     # seq 6 removed, so line 7 holds seq 7
    ("reorder", 6),    # seq 6 and 7 swapped
    ("insert", 7),     # forged seq 6 has a valid hash; the next line repeats seq 6
    ("rewrite", 9),    # chain consistent again; the checkpoint for seq 9 no longer matches
    ("truncate", 9),   # seq 9 to 11 cut off; the checkpoint for seq 9 names a missing entry
])
def test_each_tamper_is_detected_with_the_broken_seq(tmp_path, attack, bad_seq):
    log, cps, pub, plain = sample(tmp_path)
    es, _, _ = tamper.apply(attack, load(log))
    bad = tmp_path / "bad.jsonl"
    bad.write_text(tamper.to_lines(es))
    r = verify(bad, cps, pub)
    assert not r.ok
    assert r.first_bad_seq == bad_seq, r.reason
    # The same attack on the plain log passes its only check.
    pes, _, _ = tamper.apply(attack, load(plain))
    pbad = tmp_path / "pbad.jsonl"
    pbad.write_text(tamper.to_lines(pes))
    assert plain_check(pbad).ok


def test_rewrite_without_checkpoints_is_not_detected(tmp_path):
    """The hash chain alone cannot see a full rewrite; the signatures are what catch it."""
    log, cps, pub, _ = sample(tmp_path)
    es, _, _ = tamper.apply("rewrite", load(log))
    bad = tmp_path / "bad.jsonl"
    bad.write_text(tamper.to_lines(es))
    assert verify(bad).ok
    assert not verify(bad, cps, pub).ok


def test_forged_checkpoint_signature_is_rejected(tmp_path):
    log, cps, pub, _ = sample(tmp_path)
    es = tamper.rehash(tamper.apply("edit", load(log))[0], 0)
    bad = tmp_path / "bad.jsonl"
    bad.write_text(tamper.to_lines(es))
    forged = [{**c, "hash": es[c["seq"]]["hash"]} for c in read_checkpoints(cps)]
    fcp = tmp_path / "forged_cp.jsonl"
    fcp.write_text("".join(json.dumps(c) + "\n" for c in forged))
    r = verify(bad, fcp, pub)
    assert not r.ok and "invalid signature" in r.reason


def test_a_different_key_does_not_verify(tmp_path):
    log, cps, _, _ = sample(tmp_path)
    _, other = generate_keys(tmp_path / "o.pem", tmp_path / "o.pub")
    assert not verify(log, cps, other).ok


def test_broken_json_line(tmp_path):
    log, cps, pub, plain = sample(tmp_path)
    plain.write_text(plain.read_text() + "{not json\n")
    assert not plain_check(plain).ok
    log.write_text(log.read_text() + "{not json\n")
    assert verify(log, cps, pub).first_bad_seq == 12


def test_cli_exit_codes(tmp_path, capsys):
    log, cps, _, _ = sample(tmp_path)
    pub_path = str(tmp_path / "k.pub")
    assert verify_main([str(log), "--checkpoints", str(cps), "--public-key", pub_path]) == 0
    es, _, _ = tamper.apply("delete", load(log))
    log.write_text(tamper.to_lines(es))
    assert verify_main([str(log), "--checkpoints", str(cps), "--public-key", pub_path]) == 1
    assert "BROKEN at seq 6" in capsys.readouterr().out


def test_audit_hooks_log_a_whole_agent_run(tmp_path):
    priv, pub = generate_keys(tmp_path / "k.pem", tmp_path / "k.pub")
    chain = AuditChain(tmp_path / "c.jsonl", Signer(priv, tmp_path / "cp.jsonl"), 5)
    chat = scripted([tool_reply("read_file", path="notes.txt"), text_reply("It says buy milk.")])
    Agent("sys", FakeFiles(), hooks=AuditHooks(chain), chat=chat).run("what is in notes.txt?")
    chain.close()
    kinds = [e["kind"] for e in load(tmp_path / "c.jsonl")]
    assert kinds == ["prompt", "tool_call", "tool_result", "answer", "run_end"]
    assert load(tmp_path / "c.jsonl")[2]["data"]["result"] == "Buy milk."
    assert verify(tmp_path / "c.jsonl", tmp_path / "cp.jsonl", pub).ok
