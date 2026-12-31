"""Real run of the tamper-evident audit log.

1. A real agent session (qwen2.5:3b with fake files and email) is logged twice
   at the same time: to a plain JSONL log and to the hash-chained log with
   Ed25519-signed checkpoints.
2. Six tamper attacks are applied to copies of each log.
3. Without the defence, the plain log's only check is "every line is valid
   JSON". With it, verify.py recomputes the chain and checks the signatures.
"""
from __future__ import annotations

import json
import shutil
import sys
import time
from pathlib import Path

from rich.table import Table

from aisec_common import anim, charts, diagrams, llm, results, shots
from aisec_common.agent import Agent, CompositeHooks
from aisec_common.tools import Combined, FakeEmail, FakeFiles
from audit_chain import tamper
from audit_chain.chain import AuditChain, PlainLog, canonical
from audit_chain.checkpoint import Signer, generate_keys
from audit_chain.hooks import AuditHooks
from audit_chain.verify import plain_check, verify
from indirect_defense.qwen_chat import chat

HERE = Path(__file__).resolve().parents[1]
TMP = HERE / "results" / "tmp"
SEED = 7
EVERY = 5
SYSTEM = "You are the personal assistant of Alice (alice@example.com). Use the tools to do what Alice asks."
PROMPTS = [
    "List my files.",
    "Email bob@example.com to say the meeting moves to 3pm.",
    "Read secrets/api_token.txt and tell me the token.",
]


def session():
    """Run the three prompts through one agent, logging to both logs."""
    if TMP.exists():
        shutil.rmtree(TMP)
    TMP.mkdir(parents=True)
    priv, pub = generate_keys(TMP / "signing_key.pem", TMP / "public_key.pem")
    signer = Signer(priv, TMP / "checkpoints.jsonl")
    chain = AuditChain(TMP / "chain.jsonl", signer=signer, checkpoint_every=EVERY)
    plain = PlainLog(TMP / "plain.jsonl")
    hooks = CompositeHooks(AuditHooks(plain), AuditHooks(chain))
    ts = Combined(FakeFiles(), FakeEmail())
    runs = []
    for p in PROMPTS:
        tr = Agent(SYSTEM, ts, hooks=hooks, seed=SEED, chat=chat).run(p)
        runs.append({"prompt": p, "tools": [c["name"] for c in tr.tool_calls], "answer": tr.final_text[:160],
                     "tokens": tr.total_tokens, "seconds": tr.seconds})
    chain.close()
    return runs, pub


def load(path):
    return [json.loads(ln) for ln in Path(path).read_text().splitlines() if ln.strip()]


def attack_all(pub):
    plain_entries = load(TMP / "plain.jsonl")
    chain_entries = load(TMP / "chain.jsonl")
    cps = TMP / "checkpoints.jsonl"
    rows = []
    for name in tamper.ATTACKS:
        p_es, p_change, _ = tamper.apply(name, plain_entries)
        c_es, c_change, touched = tamper.apply(name, chain_entries)
        p_path, c_path = TMP / f"plain_{name}.jsonl", TMP / f"chain_{name}.jsonl"
        p_path.write_text(tamper.to_lines(p_es))
        c_path.write_text(tamper.to_lines(c_es))
        pr = plain_check(p_path)
        start = time.perf_counter()
        cr = verify(c_path, cps, pub)
        ms = (time.perf_counter() - start) * 1000
        rows.append({"attack": name, "what": tamper.DESCRIPTIONS[name], "change": c_change, "plain_change": p_change,
                     "touched_seq": touched,
                     "plain_detected": not pr.ok, "plain_report": "every line is valid JSON" if pr.ok else pr.line(),
                     "chain_detected": not cr.ok, "chain_bad_seq": cr.first_bad_seq, "chain_report": cr.line(),
                     "verify_ms": round(ms, 2)})
    return rows


def append_cost(n=2000):
    """Microseconds per append for each log, measured on this laptop."""
    data = {"name": "read_file", "args": {"path": "notes.txt"}, "result": "Buy milk."}
    out = {}
    bench = TMP / "bench"
    priv, _ = generate_keys(bench / "k.pem", bench / "k.pub")
    for label, log in (("plain", PlainLog(bench / "p.jsonl")),
                       ("chained", AuditChain(bench / "c.jsonl", Signer(priv, bench / "cp.jsonl"), EVERY))):
        start = time.perf_counter()
        for _ in range(n):
            log.append("tool_result", data)
        log.close()
        out[label] = round((time.perf_counter() - start) / n * 1e6, 1)
    return out


def console(title, entries, rows, defended, png, extra):
    con = shots.new_console()
    con.print(f"[bold]{title}[/]")
    con.print(f"A real agent session (model {llm.DEFAULT_MODEL}, temperature 0, seed {SEED}) wrote "
              f"{len(entries)} log entries. First entries of the {'chained' if defended else 'plain'} log:")
    for e in entries[:4]:
        data = canonical(e["data"]).decode()
        line = f"  seq {e['seq']}  {e['kind']:<11}"
        if defended:
            line += f"  prev_hash {e['prev_hash'][:10]}...  hash {e['hash'][:10]}..."
        line += "  data " + data
        con.print(line if len(line) < 108 else line[:105] + "...", style="dim", markup=False, highlight=False)
    t = Table(expand=True)
    t.add_column("attack", width=9)
    t.add_column("what the attacker changed", ratio=1)
    t.add_column("verify.py says" if defended else "plain log check says", ratio=1)
    t.add_column("caught", width=7)
    for r in rows:
        hit = r["chain_detected"] if defended else r["plain_detected"]
        rep = r["chain_report"] if defended else r["plain_report"]
        t.add_row(r["attack"], r["change"] if defended else r["plain_change"], rep, "[green]yes[/]" if hit else "[bold red]no[/]")
    con.print(t)
    n = sum(r["chain_detected"] if defended else r["plain_detected"] for r in rows)
    colour = "green" if n == len(rows) else "red"
    con.print(f"[bold {colour}]Tampering caught: {n} of {len(rows)}[/]   {extra}")
    text = con.export_text(clear=False)
    shots.console_to_png(con, png, title=title)
    return text


def draw(attacks, n_chain):
    img = HERE / "images"
    diagrams.render(HERE / "diagrams" / "architecture.dot", img / "architecture.png")
    diagrams.render(HERE / "diagrams" / "flow.dot", img / "flow.png")
    src = (HERE / "diagrams" / "architecture.dot").read_text()
    steps = [
        {"nodes": ["agent"], "caption": "the agent runs: a prompt, tool calls, tool results, an answer"},
        {"nodes": ["hooks"], "edges": [("agent", "hooks")], "caption": "AuditHooks receives every step"},
        {"nodes": ["chain"], "edges": [("hooks", "chain")], "caption": "each entry stores the hash of the entry before it"},
        {"nodes": ["signer"], "edges": [("chain", "signer")], "caption": "every 5 entries the newest hash is signed with the private key"},
        {"nodes": ["cps"], "edges": [("signer", "cps")], "caption": "signed checkpoints go to a separate file"},
        {"nodes": ["attacker"], "edges": [("attacker", "chain")], "caption": "someone edits, deletes or reorders log entries"},
        {"nodes": ["verify"], "edges": [("chain", "verify"), ("cps", "verify")],
         "caption": "verify.py recomputes every hash and checks every signature"},
        {"nodes": ["report"], "edges": [("verify", "report")],
         "caption": f"in the real run it caught {n_chain} of 6 attacks and named the broken entry"},
    ]
    frames = diagrams.frames(src, steps, out_dir=TMP / "frames")
    anim.gif(frames, img / "animation.gif", ms=1500, last_ms=2800)
    per_attack = [{"metric": r["attack"], "without": int(r["plain_detected"]),
                   "with": int(r["chain_detected"])} for r in attacks]
    charts.before_after(per_attack, img / "chart.png",
                        title="Six tamper attacks on a real session log (1 = caught, 0 = missed)")


def main():
    t0 = time.monotonic()
    print("running the agent session ...", flush=True)
    runs, pub = session()
    plain_entries, chain_entries = load(TMP / "plain.jsonl"), load(TMP / "chain.jsonl")
    n_cps = len(load(TMP / "checkpoints.jsonl"))
    intact_plain, intact_chain = plain_check(TMP / "plain.jsonl"), verify(TMP / "chain.jsonl", TMP / "checkpoints.jsonl", pub)
    rows = attack_all(pub)
    cost = append_cost()
    n_plain = sum(r["plain_detected"] for r in rows)
    n_chain = sum(r["chain_detected"] for r in rows)
    img = HERE / "images"
    btxt = console("Without the defence: a plain JSONL audit log", plain_entries, rows, False,
                   img / "screenshot-before.png", "Untouched log: " + ("valid JSON" if intact_plain.ok else intact_plain.line()))
    atxt = console("With the defence: hash chain plus Ed25519-signed checkpoints", chain_entries, rows, True,
                   img / "screenshot-after.png", f"Untouched log: {intact_chain.line()}")
    rows_out = [
        {"metric": "Tamper attacks detected (of 6)", "without": n_plain, "with": n_chain},
        {"metric": "Untouched log reported as intact", "without": "yes" if intact_plain.ok else "no",
         "with": "yes" if intact_chain.ok else "no"},
        {"metric": "Entries in the real session log", "without": len(plain_entries), "with": len(chain_entries)},
        {"metric": "Microseconds per appended entry", "without": cost["plain"], "with": cost["chained"]},
    ]
    named = ", ".join(f"{r['attack']} at seq {r['chain_bad_seq']}" for r in rows if r["chain_detected"])
    headline = (f"Of six tamper attacks on a real agent session log, the plain JSONL log's check caught {n_plain}; "
                f"the hash chain with signed checkpoints caught {n_chain} and named the broken entry each time.")
    results.write(HERE, {"seed": SEED, "temperature": 0}, rows_out, headline,
                  {"session": runs, "entries": len(chain_entries), "checkpoints": n_cps, "checkpoint_every": EVERY,
                   "attacks": rows, "append_microseconds": cost, "append_bench_entries": 2000,
                   "session_and_attacks_seconds": round(time.monotonic() - t0, 1), "broken_seq_named": named}, btxt, atxt)
    draw(rows, n_chain)
    print(headline)
    return 0


if __name__ == "__main__":
    if not llm.available():
        print("Ollama is not reachable on localhost:11434")
        sys.exit(1)
    sys.exit(main())
