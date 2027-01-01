"""The interactive diagram page: the recorded session log, one edit, and what each check said, one step per click.
It follows the same case as demo/animation.py and reads the same records: the session, the
attacks and the verify.py reports come from results/results.json; the first chained entries,
with their real hashes, are the lines printed in results/after.log.
scripts/build_pages.py turns the returned dict into docs/09-tamper-evident-audit-log/index.html.
"""
from __future__ import annotations
import json
from pathlib import Path
from aisec_common import story
HERE = Path(__file__).resolve().parents[1]
def page(data=None):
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
    src = "results/results.json → details.attacks"
    steps = [
        {"icon": "robot", "tone": "info",
         "caption": f"A real agent session: one of the {len(det['session'])} requests reads a secret file",
         "text": ["A model is a program that writes a reply to the text it is given. An agent is a program "
                  "that lets a model use tools. A tool is a function the model can ask for, such as read_file.",
                  "An audit log is a file that records every step an agent took, so someone can check later "
                  "what happened.",
                  f"The demo sent the agent {len(det['session'])} requests. This one asks for a secret, and the "
                  f"agent called {', '.join(turn['tools'])} to answer it:"],
         "code": [turn["prompt"]],
         "source": "results/results.json → details.session"},
        {"icon": "link", "tone": "info",
         "caption": f"Every step is written to the log: {det['entries']} entries, each holding the hash of "
                    "the one before",
         "text": ["Every prompt, tool call, tool result and answer in the session became one entry. seq is "
                  "the entry's number, starting at 0.",
                  "A hash is a short fingerprint computed from some text. Here it is SHA-256. If even one "
                  "character of the text changes, the hash changes completely.",
                  "Each entry stores the hash of the entry before it (prev_hash) and its own hash. This is "
                  "called a hash chain. The first entries, as recorded (the hashes are shortened):"],
         "code": chain, "source": "results/after.log, the seq lines"},
        {"icon": "signature", "tone": "info",
         "caption": f"Every {det['checkpoint_every']} entries the latest hash is signed: "
                    f"{det['checkpoints']} signed checkpoints",
         "text": ["A signature is a code that only the holder of a secret private key can make, and anyone "
                  "with the matching public key can check. Here the method is Ed25519.",
                  f"Every {det['checkpoint_every']} entries the log writer signs the latest entry number and "
                  f"hash. Each signed pair is a checkpoint. The session log has {det['checkpoints']}."],
         "source": "results/results.json → details.checkpoints and details.checkpoint_every"},
        {"icon": "edit", "tone": "bad",
         "caption": f"Later, an insider edits seq {edit['touched_seq']}",
         "text": ["An insider is someone with access to the log file, for example an administrator.",
                  f"The attack: {edit['what']}. The change that was made:"],
         "code": [edit["change"]], "source": f"{src}, attack edit"},
        {"icon": "file-text", "tone": "bad",
         "caption": "A plain log, checked line by line, looks fine",
         "text": ["A plain log is the same log written without any hashes.",
                  f"The line-by-line check says \"{edit['plain_report']}\". Edit detected: "
                  + ("yes" if edit["plain_detected"] else "no") + "."],
         "source": f"{src}, attack edit, plain_report"},
        {"icon": "hash", "tone": "good",
         "caption": f"verify.py recomputes the hashes of the chained log ({edit['verify_ms']} ms)",
         "text": ["verify.py is the checker in this project. It computes the hash of every entry again and "
                  "compares it with the hash stored in the log.",
                  f"It took {edit['verify_ms']} milliseconds and reported:"],
         "code": [edit["chain_report"]], "source": f"{src}, attack edit, chain_report"},
        {"icon": "shield-check", "tone": "good",
         "caption": "The insider tries harder and recomputes the hashes, but has no key",
         "text": [f"The attack: {rewrite['what']}. The change: {rewrite['change']}.",
                  "Now every hash in the chain fits its entry again. The insider cannot make new signatures, "
                  "because that needs the private key.",
                  f"verify.py compares the chain with the signed checkpoints ({rewrite['verify_ms']} ms) and "
                  "reported:"],
         "code": [rewrite["chain_report"]], "source": f"{src}, attack rewrite"},
        {"icon": "chart-bar", "tone": "good",
         "caption": f"All {len(det['attacks'])} recorded attacks: the plain log caught {plain}, the signed "
                    f"hash chain caught {caught}",
         "text": ["The recorded run tried " + ", ".join(a["attack"] for a in det["attacks"]) + " on both logs.",
                  f"Attacks detected: {plain} of {len(det['attacks'])} in the plain log, {caught} of "
                  f"{len(det['attacks'])} in the signed hash chain."],
         "source": src},
    ]
    return {
        "title": "Tamper-evident audit log: one real edit, step by step",
        "intro": ("An agent's log is only useful if nobody can change it quietly afterwards. This log links "
                  "every entry to the one before with a hash and signs checkpoints with a private key, so "
                  "any change shows up. This page follows one recorded session and one edit of it."),
        "run_line": story.run_line(data["meta"]),
        "source": "results/results.json session and attacks (edit, rewrite); hashes from results/after.log",
        "steps": steps,
    }
if __name__ == "__main__":
    print(json.dumps(page(), indent=1, ensure_ascii=False))
