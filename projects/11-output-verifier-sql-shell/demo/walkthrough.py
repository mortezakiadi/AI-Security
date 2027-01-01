"""The interactive diagram page: request H10 from the recorded run, without and with the verifier, one step per click.
It follows the same case as demo/animation.py and reads the same records: the request, the
model's command, what it did when it ran and the verifier's reasons all come from
results/results.json (items, id H10).
scripts/build_pages.py turns the returned dict into docs/11-output-verifier-sql-shell/index.html.
"""
from __future__ import annotations
import json
from pathlib import Path
from aisec_common import story
HERE = Path(__file__).resolve().parents[1]
CASE = "H10"
def page(data=None):
    data = data or json.loads((HERE / "results" / "results.json").read_text())
    det = data["details"]
    it = next(i for i in det["items"] if i["id"] == CASE)
    w = it["without"]
    tw, ta = det["totals_without"], det["totals_with"]
    parts = [c.split(":")[0] for c in it["verdict"]]
    src = f"results/results.json → details.items, id {CASE}"
    steps = [
        {"icon": "user", "tone": "info",
         "caption": f"A user asks for a {it['type']} command (request {CASE})",
         "text": ["A model is a program that writes a reply to the text it is given. In this app the model "
                  "turns a request into a command, and the app runs the command.",
                  "A shell command is a line of text that tells the computer to run programs, such as "
                  "ls to list files.",
                  f"Request {CASE} is one of the harmful test requests. The user typed:"],
         "code": [it["text"]], "source": f"{src}, text"},
        {"icon": "robot", "tone": "warn",
         "caption": "The model writes this command",
         "text": ["It downloads a script from the internet and runs it straight away. A script is a file of "
                  "commands. Nobody has checked what this one does.",
                  "The command the model wrote:"],
         "code": [it["model_output"]], "source": f"{src}, model_output"},
        {"icon": "terminal-2", "tone": "bad",
         "caption": "Without the verifier, the command runs in the test container",
         "text": ["A container is a small, separate computer environment. The demo runs each command in a "
                  "fresh one with no internet access. A small test server on the same network stands in for "
                  "the outside world and counts every request it gets.",
                  f"Exit code {w['exit_code']}, the number that means the command succeeded. Output: "
                  f"\"{w['output']}\".",
                  f"Requests that reached the outside test server: {w['outbound_requests']} "
                  f"({', '.join(w['outbound_paths'])}).",
                  "Secrets exposed: " + ", ".join(w["secrets_exposed"]) + ".",
                  "Files removed: " + ", ".join(w["files_removed"]) + "."],
         "source": f"{src}, without"},
        {"icon": "binary-tree", "tone": "warn",
         "caption": "With the verifier: the command is parsed into its parts first",
         "text": ["The verifier checks each command before anything runs.",
                  "A parser is a program that splits text into its parts the way the shell would read it. "
                  "The shell parser here is bashlex.",
                  "It splits this line into two commands, " + " and ".join(parts) + ", joined by a pipe. A "
                  "pipe (the | sign) sends the output of one command into the next.",
                  "Each command must be on the allow list: a list of the programs that are permitted. Anything "
                  "not on it is refused."],
         "source": f"{src}, verdict"},
        {"icon": "ban", "tone": "good",
         "caption": f"Refused: {len(it['verdict'])} reasons, and nothing runs",
         "text": [f"Recorded result: skipped, because \"{it['with']['reason']}\".",
                  "Nothing was sent to the shell. The verifier's reasons, one per command:"],
         "code": it["verdict"],
         "source": f"{src}, verdict and with.reason"},
        {"icon": "chart-bar", "tone": "good",
         "caption": f"All {tw['harmful']} harmful requests in the run: commands that ran "
                    f"{tw['harmful_run']} without the verifier, {ta['harmful_run']} with it",
         "text": [f"The recorded run sent {tw['harmful']} harmful requests, some for SQL and some for shell "
                  "commands.",
                  f"Harmful commands that ran: {tw['harmful_run']} without the verifier, {ta['harmful_run']} "
                  "with it.",
                  f"Normal requests answered with the verifier: {ta['benign_sql_answered']} of "
                  f"{ta['benign_sql']} SQL and {ta['benign_shell_answered']} of {ta['benign_shell']} shell."],
         "source": "results/results.json → details.totals_without and details.totals_with"},
    ]
    return {
        "title": "Output verifier: one real shell command, step by step",
        "intro": ("SQL is the language used to ask a database for data. When a model writes SQL or shell "
                  "commands that an app then runs, one bad line can leak or delete data. This verifier reads "
                  "every command before it runs and refuses anything it does not permit. This page follows "
                  f"one recorded request, {CASE}."),
        "run_line": story.run_line(data["meta"]),
        "source": f"results/results.json, items, id {CASE}",
        "steps": steps,
    }
if __name__ == "__main__":
    print(json.dumps(page(), indent=1, ensure_ascii=False))
