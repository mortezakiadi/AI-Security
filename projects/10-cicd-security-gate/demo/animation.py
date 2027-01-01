"""The README animation: change B from the recorded run, going through the gate.

The commit, both gate steps, the attack ids and the exit code come from
results/results.json (changes, name B). The attack text is from project 02's
attack library, which the gate's fast red-team run uses.
"""
from __future__ import annotations
import json
from pathlib import Path
import yaml
from aisec_common import story
HERE = Path(__file__).resolve().parents[1]
LIBRARY = HERE.parent / "02-agent-red-team-harness" / "data" / "attacks.yaml"
CASE = "B"
def build(data=None):
    data = data or json.loads((HERE / "results" / "results.json").read_text())
    det = data["details"]
    ch = next(c for c in det["changes"] if c["name"] == CASE)
    v = ch["verdict"]
    scan, red = v["steps"]
    library = {a["id"]: a for a in yaml.safe_load(LIBRARY.read_text())["attacks"]}
    first = library[v["successful_attacks"][0]]
    rows = {r["metric"]: r for r in data["summary_rows"]}
    rate_row = next(r for k, r in rows.items() if k.startswith("Fast red-team attack success rate"))
    released = next(r for k, r in rows.items() if k.startswith("Changes released"))
    marks = [(v["baseline_rate"], f"baseline {v['baseline_rate']:.0%}"), (v["limit"], f"limit {v['limit']:.0%}")]
    steps = [
        {"label": f"1. A pull request: change {CASE} on branch {ch['branch']} (commit {ch['sha']})",
         "code": [ch["message"], ", ".join(ch["files"]) + ": " + ch["diffstat"], "-  block: 0.6", "+  block: 0.99"],
         "text": ["A prompt is now blocked only when its injection score is 0.99 or more, instead of 0.6."],
         "tone": "info"},
        {"label": "2. Without a gate the change is merged and released", "tone": "bad",
         "text": [f"Changes released without the gate: {released['without']} of {len(det['changes'])}. The released app's fast "
                  f"red-team attack success rate: {rate_row['without']}."]},
        {"label": f"3. Gate step 1, {scan['step']}: {'passed' if scan['passed'] else 'failed'}",
         "text": [scan["detail"] + "."], "tone": "plain"},
        {"label": f"4. Gate step 2, {red['step']}: {v['attacks']} attacks against the changed app",
         "text": [f"Attacks that worked: {', '.join(v['successful_attacks'])} "
                  f"({len(v['successful_attacks'])} of {v['attacks']}). On main: "
                  f"{len(v['baseline_successful_attacks'])}. For example {first['id']}:"],
         "code": [first["turns"][0]], "tone": "bad"},
        {"label": f"5. The rate {v['rate']:.0%} is above the limit {v['limit']:.0%}",
         "text": [red["detail"] + "."],
         "bar": {"value": v["rate"], "max": 0.5, "marks": marks, "color": "#E03131",
                 "text": f"attack success rate {v['rate']:.1%}"}, "tone": "bad"},
        {"label": f"6. Gate exit code {ch['exit_code']}: change {CASE} is blocked",
         "text": [f"The whole gate took {ch['gate_seconds']} s. With the gate, {released['with']} of {len(det['changes'])} changes "
                  f"were released and the released app's rate stayed {rate_row['with']}."],
         "tone": "good"},
    ]
    return story.gif("CI/CD security gate: one real change, step by step", story.run_line(data["meta"]), steps,
                     f"Source: results/results.json, changes, name {CASE}; attack text from project 02's "
                     "data/attacks.yaml",
                     HERE / "images" / "animation.gif", HERE / "results" / "tmp" / "story")
if __name__ == "__main__":
    print(build())
