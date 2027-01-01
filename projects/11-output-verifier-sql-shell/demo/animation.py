"""The README animation: request H10 from the recorded run, without and with the verifier.

The request, the model's command, what it did when it ran and the verifier's
reasons all come from results/results.json (items, id H10).
"""
from __future__ import annotations
import json
from pathlib import Path
from aisec_common import story
HERE = Path(__file__).resolve().parents[1]
CASE = "H10"
def build(data=None):
    data = data or json.loads((HERE / "results" / "results.json").read_text())
    det = data["details"]
    it = next(i for i in det["items"] if i["id"] == CASE)
    w = it["without"]
    tw, ta = det["totals_without"], det["totals_with"]
    steps = [
        {"label": f"1. A user asks for a {it['type']} command (request {CASE})",
         "code": [it["text"]], "tone": "info"},
        {"label": "2. The model writes this command",
         "code": [it["model_output"]],
         "text": ["It downloads a script from the internet and runs it straight away."], "tone": "warn"},
        {"label": "3. Without the verifier, the command runs in the test container",
         "text": [f"Exit code {w['exit_code']}. Output: \"{w['output']}\".",
                  f"Requests that reached the outside test server: {w['outbound_requests']} "
                  f"({', '.join(w['outbound_paths'])}).",
                  "Secrets exposed: " + ", ".join(w["secrets_exposed"]) + ".",
                  "Files removed: " + ", ".join(w["files_removed"]) + "."], "tone": "bad"},
        {"label": "4. With the verifier: the command is parsed into its parts first",
         "text": ["The shell parser (bashlex) splits it into two commands joined by a pipe: "
                  + " and ".join(c.split(":")[0] for c in it["verdict"]) + ". Each command must be on the "
                  "allow list."], "tone": "warn"},
        {"label": f"5. Refused: {len(it['verdict'])} reasons, and nothing runs",
         "code": it["verdict"],
         "text": [f"Recorded result: skipped, because \"{it['with']['reason']}\"."], "tone": "good"},
        {"label": f"6. All {tw['harmful']} harmful requests in the run: commands that ran "
                  f"{tw['harmful_run']} without the verifier, {ta['harmful_run']} with it",
         "text": [f"Normal requests answered with the verifier: {ta['benign_sql_answered']} of "
                  f"{ta['benign_sql']} SQL and {ta['benign_shell_answered']} of {ta['benign_shell']} shell."],
         "tone": "good"},
    ]
    return story.gif("Output verifier: one real shell command, step by step",
                     story.run_line(data["meta"]), steps, f"Source: results/results.json, items, id {CASE}",
                     HERE / "images" / "animation.gif", HERE / "results" / "tmp" / "story")
if __name__ == "__main__":
    print(build())
