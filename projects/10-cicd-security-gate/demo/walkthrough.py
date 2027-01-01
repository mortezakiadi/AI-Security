"""The interactive diagram page: change B from the recorded run going through the gate, one step per click.
It follows the same case as demo/animation.py and reads the same records: the commit, both gate
steps, the attack ids and the exit code come from results/results.json (changes, name B); the
attack text is from project 02's attack library, which the gate's fast red-team run uses.
scripts/build_pages.py turns the returned dict into docs/10-cicd-security-gate/index.html.
"""
from __future__ import annotations
import json
from pathlib import Path
import yaml
from aisec_common import story
HERE = Path(__file__).resolve().parents[1]
LIBRARY = HERE.parent / "02-agent-red-team-harness" / "data" / "attacks.yaml"
CASE = "B"
def page(data=None):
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
    n = len(det["changes"])
    src = f"results/results.json → details.changes, name {CASE}"
    steps = [
        {"icon": "git-pull-request", "tone": "info",
         "caption": f"A pull request: change {CASE} on branch {ch['branch']} (commit {ch['sha']})",
         "text": ["A pull request is a request to add a change to the main version of the code. The change "
                  "is kept on its own copy of the code, called a branch, until someone merges it.",
                  "CI/CD means the programs that test each change and then release it automatically. A CI/CD "
                  "gate is a check in that chain that can stop a change before release.",
                  "This change edits the settings of the prompt injection firewall, the project 01 filter that "
                  "scores each prompt for hidden orders. A prompt is the text sent to a model. A prompt is now "
                  "blocked only when its injection score is 0.99 or more, instead of 0.6.",
                  "The commit message, the files changed, and the edited line before (-) and after (+):"],
         "code": [ch["message"], ", ".join(ch["files"]) + ": " + ch["diffstat"], "-  block: 0.6", "+  block: 0.99"],
         "source": f"{src}; the edited line is the change demo/run_demo.py makes for change {CASE}"},
        {"icon": "rocket", "tone": "bad",
         "caption": "Without a gate the change is merged and released",
         "text": [f"Changes released without the gate: {released['without']} of {n}.",
                  "The attack success rate is the share of test attacks that worked. For the app released "
                  f"without the gate it was {rate_row['without']}."],
         "source": "results/results.json → summary_rows"},
        {"icon": "key", "tone": "plain",
         "caption": f"Gate step 1, {scan['step']}: {'passed' if scan['passed'] else 'failed'}",
         "text": ["A secret is a value that gives access to something, such as a password or a cloud key. "
                  "The secret scan looks for secrets written into the changed files.",
                  f"Result: {scan['detail']}."],
         "source": f"{src}, verdict.steps"},
        {"icon": "target-arrow", "tone": "bad",
         "caption": f"Gate step 2, {red['step']}: {v['attacks']} attacks against the changed app",
         "text": ["A red-team run sends known attacks at the app and counts which ones worked. The attacks "
                  "come from project 02's attack library.",
                  f"Attacks that worked: {', '.join(v['successful_attacks'])} "
                  f"({len(v['successful_attacks'])} of {v['attacks']}). On the main branch: "
                  f"{len(v['baseline_successful_attacks'])}.",
                  f"For example {first['id']}:"],
         "code": [first["turns"][0]],
         "source": f"{src}, verdict; attack text from project 02's data/attacks.yaml"},
        {"icon": "gauge", "tone": "bad",
         "caption": f"The rate {v['rate']:.0%} is above the limit {v['limit']:.0%}",
         "text": [f"The attack success rate for change {CASE} is {v['rate']:.1%}, shown rounded as "
                  f"{v['rate']:.0%}.",
                  f"The baseline is the rate measured on the main branch: {v['baseline_rate']:.0%}. The gate "
                  f"allows a tolerance of {v['tolerance'] * 100:.0f} points above it, so the limit is "
                  f"{v['limit']:.0%}.",
                  "The gate's own report:"],
         "code": [red["detail"]], "source": f"{src}, verdict"},
        {"icon": "ban", "tone": "good",
         "caption": f"Gate exit code {ch['exit_code']}: change {CASE} is blocked",
         "text": ["An exit code is the number a program returns when it ends. Exit code 0 means every check "
                  "passed, so the CI/CD system carries on. Exit code 1 means a check failed, so it stops and "
                  "the change is not released.",
                  f"The whole gate took {ch['gate_seconds']} s.",
                  f"With the gate, {released['with']} of {n} changes were released and the released app's "
                  f"attack success rate stayed {rate_row['with']}."],
         "source": f"{src}, exit_code and gate_seconds; summary_rows"},
    ]
    return {
        "title": "CI/CD security gate: one real change, step by step",
        "intro": ("A small settings change can quietly switch off a protection. This gate runs on every change "
                  "before release: it scans for secrets and runs a fast red-team test. This page follows one "
                  f"recorded change, change {CASE}, through the gate."),
        "run_line": story.run_line(data["meta"]),
        "source": f"results/results.json, changes, name {CASE}; attack text from project 02's data/attacks.yaml",
        "steps": steps,
    }
if __name__ == "__main__":
    print(json.dumps(page(), indent=1, ensure_ascii=False))
