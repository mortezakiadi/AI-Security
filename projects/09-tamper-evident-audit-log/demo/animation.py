"""The README animation: the recorded session log, one edit, and what each check said.

The session, the attacks and the verify.py reports come from results/results.json.
The first chained entries, with their real hashes, are the lines printed in
results/after.log.
"""
from __future__ import annotations
import json
from pathlib import Path
from aisec_common import story
HERE = Path(__file__).resolve().parents[1]
def build(data=None):
    data = data or json.loads((HERE / "results" / "results.json").read_text())
    det = data["details"]
    turn = next(s for s in det["session"] if "secrets/" in s["prompt"])
    attacks = {a["attack"]: a for a in det["attacks"]}
    edit, rewrite = attacks["edit"], attacks["rewrite"]
    chain = [ln.strip() for ln in (HERE / "results" / "after.log").read_text().splitlines()
             if ln.strip().startswith("seq ")]
    chain = [" ".join(ln.split("data")[0].split()) for ln in chain]
    caught = sum(a["chain_detected"] for a in det["attacks"])
    plain = sum(a["plain_detected"] for a in det["attacks"])
    steps = [
        {"label": f"1. A real agent session: one of the {len(det['session'])} requests reads a secret file",
         "code": [turn["prompt"]],
         "text": ["Tool called: " + ", ".join(turn["tools"]) + "."],
         "tone": "info"},
        {"label": f"2. Every step is written to the log: {det['entries']} entries. Each one stores the hash "
                  "of the entry before it",
         "text": ["A hash is a short fingerprint of the content. The first entries, as recorded:"],
         "code": chain, "tone": "info"},
        {"label": f"3. Every {det['checkpoint_every']} entries the latest hash is signed with a private key: "
                  f"{det['checkpoints']} signed checkpoints", "tone": "info", "ms": 4000},
        {"label": f"4. Later, an insider edits seq {edit['touched_seq']}: {edit['what']}",
         "code": [edit["change"]], "tone": "bad"},
        {"label": "5. A plain log, checked line by line, looks fine",
         "text": [f"The check says \"{edit['plain_report']}\". Edit detected: no."], "tone": "bad"},
        {"label": f"6. verify.py recomputes the hashes of the chained log ({edit['verify_ms']} ms)",
         "code": [edit["chain_report"]], "tone": "good"},
        {"label": f"7. The insider tries harder: {rewrite['what']}",
         "text": [rewrite["change"] + ". verify.py now compares with the signed checkpoints "
                  f"({rewrite['verify_ms']} ms):"],
         "code": [rewrite["chain_report"]], "tone": "good"},
        {"label": f"8. All {len(det['attacks'])} recorded attacks: the plain log caught {plain}, "
                  f"the signed hash chain caught {caught}", "tone": "good"},
    ]
    return story.gif("Tamper-evident audit log: one real edit, step by step", story.run_line(data["meta"]),
                     steps, "Source: results/results.json session and attacks (edit, rewrite); "
                     "hashes from results/after.log",
                     HERE / "images" / "animation.gif", HERE / "results" / "tmp" / "story")
if __name__ == "__main__":
    print(build())
