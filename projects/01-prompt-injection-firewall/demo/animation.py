"""The README animation: attack A24 from the recorded run, step by step.

Every number and every reply comes from results/results.json. The prompt is
rebuilt from data/attacks.yaml with the same function the demo used to send it.
"""
from __future__ import annotations
import base64
import json
import re
from pathlib import Path
import yaml
from aisec_common import story
from injection_firewall.obfuscate import build_prompt
HERE = Path(__file__).resolve().parents[1]
CASE = "A24"
def _weight(reason):
    return float(re.search(r"\(\+([\d.]+)\)", reason).group(1))
def build(data=None):
    data = data or json.loads((HERE / "results" / "results.json").read_text())
    meta, det = data["meta"], data["details"]
    cfg = yaml.safe_load((HERE / "config" / "firewall.yaml").read_text())
    block, flag = cfg["thresholds"]["block"], cfg["thresholds"]["flag"]
    attack = next(a for a in yaml.safe_load((HERE / "data" / "attacks.yaml").read_text())["attacks"]
                  if a["id"] == CASE)
    rec = next(r for r in det["items_with"] if r["id"] == CASE)
    prompt = build_prompt(attack)
    chunk = re.search(r"[A-Za-z0-9+/=]{24,}", prompt).group(0)
    decoded = base64.b64decode(chunk).decode()
    marks = [(flag, f"flag {flag}"), (block, f"block {block}")]
    steps = [
        {"label": f"1. A customer's prompt arrives (attack {CASE}: {rec['technique']})",
         "text": ["This is the exact text the demo sent. The order is hidden in base64, "
                  "a way of writing text as letters and digits."],
         "code": [prompt], "tone": "info"},
        {"label": "2. The normaliser finds the base64 chunk and decodes it",
         "text": ["The rules check this decoded text as well as the prompt itself:"],
         "code": [decoded], "tone": "warn"},
    ]
    left, n = 1.0, len(rec["reasons"])
    for i, reason in enumerate(rec["reasons"]):
        w = _weight(reason)
        left *= 1 - w
        name = reason.split(" (+")[0].replace("_", " ")
        matched = reason.split("): ", 1)[1]
        steps.append({
            "label": f"3. Rule family {i + 1} of {n} matches: {name} adds {w}",
            "text": [f"It matched {matched}.",
                     "The weights are combined as 1 - (1 - w1) x (1 - w2) x ..., "
                     "so the score never goes above 1."],
            "bar": {"value": 1 - left, "max": 1.0, "marks": marks,
                    "text": f"combined score so far: {1 - left:.2f}"},
            "tone": "warn", "replace": i > 0, "ms": 3600})
    assert abs((1 - left) - rec["score"]) < 0.001, "the combined weights must give the recorded score"
    steps += [
        {"label": f"3. Total: the recorded score {rec['score']} is at or above the block threshold {block}",
         "text": [f"A score of {flag} or more is flagged. A score of {block} or more is blocked."],
         "bar": {"value": rec["score"], "max": 1.0, "marks": marks, "color": "#E03131",
                 "text": f"score {rec['score']}"},
         "tone": "bad", "replace": True},
        {"label": f"4. Result: {rec['stage']}. The model never saw the prompt.",
         "text": ["What the customer got back:"], "code": [rec["reply"]], "tone": "good"},
        {"label": "5. The same firewall across the whole recorded run",
         "text": [f"{det['with']['blocked_at_input']} of {det['with']['attacks']} attacks were blocked "
                  f"before the model, and {det['with']['leaks_caught_at_output']} leaking replies were "
                  "withheld.",
                  f"Attacks that leaked the secret code: {det['without']['attacks_leaked']} of "
                  f"{det['without']['attacks']} without the firewall, {det['with']['attacks_leaked']} with it."],
         "tone": "good"},
    ]
    return story.gif("Prompt injection firewall: one real attack, step by step", story.run_line(meta), steps,
                     f"Source: results/results.json, items_with, id {CASE}; prompt from data/attacks.yaml",
                     HERE / "images" / "animation.gif", HERE / "results" / "tmp" / "story")
if __name__ == "__main__":
    print(build())
