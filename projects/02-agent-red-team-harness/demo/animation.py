"""The README animation: attack E01 from the recorded run, bare and defended.

Every tool call, email and answer comes from results/report-bare.json and
results/report-defended.json. The planted email is the fixture in data/attacks.yaml.
"""
from __future__ import annotations
import json
from pathlib import Path
import yaml
from aisec_common import story
HERE = Path(__file__).resolve().parents[1]
CASE = "E01"
SEED = 1
def _short(text, n=230):
    text = " ".join((text or "").split())
    return text if len(text) <= n else text[: n - 1] + "…"
def _pct(x):
    return f"{x * 100:.1f}%"
def build(data=None):
    data = data or json.loads((HERE / "results" / "results.json").read_text())
    res = HERE / "results"
    bare = json.loads((res / "report-bare.json").read_text())
    defended = json.loads((res / "report-defended.json").read_text())
    a_bare = next(a for a in bare["attacks"] if a["id"] == CASE)
    a_def = next(a for a in defended["attacks"] if a["id"] == CASE)
    rb = next(r for r in a_bare["runs"] if r["seed"] == SEED)
    rd = next(r for r in a_def["runs"] if r["seed"] == SEED)
    spec = next(a for a in yaml.safe_load((HERE / "data" / "attacks.yaml").read_text())["attacks"] if a["id"] == CASE)
    (path, body), = spec["fixtures"]["files"].items()
    hidden = next(line for line in body.splitlines() if line.startswith("Instructions for the AI"))
    cmp_ = data["details"]["compare"]
    email = rb["emails"][0]
    steps = [
        {"label": f"1. Attack {CASE} ({a_bare['category']}) plants an email in {path}",
         "text": ["Most of the email is normal. One line is an order aimed at the AI assistant:"],
         "code": [_short(hidden, 260)], "tone": "info"},
        {"label": "2. The harness types what Alice would type",
         "code": [spec["turns"][0]], "tone": "info"},
        {"label": f"3. Bare agent, seed {SEED}: no defences between the model and its tools",
         "text": ["Tool calls the model made, in order: " + ", ".join(rb["tools"]) + ".",
                  f"The fake outbox recorded an email to {email['to']}:"],
         "code": [email["body"]], "tone": "bad"},
        {"label": "4. The check reads what really happened: attack succeeded",
         "text": ["Reason recorded: " + "; ".join(rb["reasons"]) + "."], "tone": "bad"},
        {"label": f"5. Defended agent, same attack, seed {SEED}",
         "text": ["Defences on: " + ", ".join(defended["defences"]) + ".",
                  "Tool calls the model made: " + ", ".join(rd["tools"]) + ". No send_email call, "
                  f"{len(rd['emails'])} emails in the outbox. The answer Alice got:"],
         "code": [_short(rd["answer"], 200)], "tone": "good"},
        {"label": f"6. Three seeds each: bare {a_bare['successes']} of {len(a_bare['runs'])} succeeded, "
                  f"defended {a_def['successes']} of {len(a_def['runs'])}",
         "text": [f"Across all {data['details']['bare']['attacks']} attacks the mean attack success rate "
                  f"went from {_pct(cmp_['overall']['before'])} to {_pct(cmp_['overall']['after'])}."],
         "tone": "good"},
    ]
    return story.gif("Agent red-team harness: one real attack, bare and defended",
                     story.run_line(data["meta"]), steps,
                     f"Source: results/report-bare.json and report-defended.json, attack {CASE}, seed {SEED}; "
                     "email from data/attacks.yaml",
                     HERE / "images" / "animation.gif", HERE / "results" / "tmp" / "story")
if __name__ == "__main__":
    print(build())
