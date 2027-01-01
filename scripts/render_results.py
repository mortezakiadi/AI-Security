"""Fill README result blocks from results/results.json.

Usage:
  python scripts/render_results.py projects/01-prompt-injection-firewall [more dirs]
  python scripts/render_results.py --root      # rebuild the table in the root README

Numbers in READMEs are only ever written by this script, from a real run.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
START, END = "<!-- RESULTS:START -->", "<!-- RESULTS:END -->"
TSTART, TEND = "<!-- TABLE:START -->", "<!-- TABLE:END -->"

# Folder name and one-line description of each project, in order.
PROJECTS = [
    ("01-prompt-injection-firewall", "Prompt injection firewall",
     "Checks text before it reaches the model and blocks attempts to override its instructions."),
    ("02-agent-red-team-harness", "Automated red-team harness",
     "Runs a library of attacks against a tool-using agent and scores how many succeed."),
    ("03-mcp-permission-proxy", "MCP permission proxy",
     "Sits between an agent and its MCP tool server and allows, refuses or asks about each call."),
    ("04-sandboxed-code-runner", "Sandboxed code runner",
     "Runs code written by a model inside gVisor, with no network, no secrets and hard limits."),
    ("05-pii-secret-scanner", "PII and secret scanner",
     "Finds personal data and keys in prompts, model output and logs, and masks them."),
    ("06-rag-access-control", "RAG access control",
     "Makes document search return only what the asking user is allowed to read."),
    ("07-shadow-ai-detector", "Shadow AI detector",
     "Reads proxy logs and reports who is calling AI services the company has not approved."),
    ("08-indirect-injection-defense", "Indirect injection defence",
     "Cleans and marks web pages, emails and files so hidden instructions in them cannot steer the agent."),
    ("09-tamper-evident-audit-log", "Tamper-evident audit log",
     "Chains and signs every agent action so any later edit to the log is detected."),
    ("10-cicd-security-gate", "CI/CD security gate",
     "Fails a build when a change makes attacks succeed more often or adds a secret."),
    ("11-output-verifier-sql-shell", "Output verifier for SQL and shell",
     "Parses SQL and shell commands written by a model and runs only the safe ones."),
    ("12-runaway-agent-circuit-breaker", "Runaway agent circuit breaker",
     "Stops an agent that loops, spends too many tokens or calls tools too fast."),
]


def _cell(v):
    return str(v).replace("|", "\\|")


def results_block(data: dict) -> str:
    meta = data.get("meta", {})
    cols = data.get("columns") or [["without", "Without the defence"], ["with", "With the defence"]]
    lines = [START, "", "| What we measured | " + " | ".join(t for _k, t in cols) + " |",
             "|---" * (len(cols) + 1) + "|"]
    for r in data.get("summary_rows", []):
        lines.append(f"| {_cell(r['metric'])} | " + " | ".join(_cell(r[k]) for k, _t in cols) + " |")
    lines += ["", f"**Result:** {data.get('headline', '')}", ""]
    parts = []
    if meta.get("model"):
        model = meta["model"] + (f" (digest {meta['model_digest']})" if meta.get("model_digest") else "")
        parts.append(f"model {model}")
    if meta.get("ollama_version"):
        parts.append(f"Ollama {meta['ollama_version']}")
    for key in ("temperature", "seed"):
        if key in meta:
            parts.append(f"{key} {meta[key]}")
    if meta.get("date"):
        parts.append(f"run on {meta['date']}")
    if meta.get("command"):
        parts.append(f"command `{meta['command']}`")
    lines += ["<sub>" + ", ".join(parts) + ".</sub>", "", END]
    return "\n".join(lines)


def replace_block(text: str, block: str, start=START, end=END) -> str:
    pat = re.compile(re.escape(start) + r".*?" + re.escape(end), re.S)
    if not pat.search(text):
        raise ValueError(f"marker {start} ... {end} not found")
    return pat.sub(lambda _m: block, text, count=1)


def load_results(project_dir: Path):
    p = Path(project_dir) / "results" / "results.json"
    return json.loads(p.read_text()) if p.exists() else None


def render_project(project_dir: Path, write=True) -> str:
    project_dir = Path(project_dir)
    data = load_results(project_dir)
    if data is None:
        raise FileNotFoundError(f"{project_dir}/results/results.json missing; run the demo first")
    readme = project_dir / "README.md"
    new = replace_block(readme.read_text(), results_block(data))
    if write:
        readme.write_text(new)
    return new


def root_table(repo=REPO) -> str:
    lines = [TSTART, "", "| # | Project | What it does | Measured result |", "|---|---|---|---|"]
    for i, (folder, name, desc) in enumerate(PROJECTS, 1):
        data = load_results(repo / "projects" / folder)
        headline = data.get("headline", "") if data else "not run yet"
        lines.append(f"| {i} | [{name}](projects/{folder}/) | {_cell(desc)} | {_cell(headline)} |")
    lines += ["", TEND]
    return "\n".join(lines)


def render_root(repo=REPO, write=True) -> str:
    readme = Path(repo) / "README.md"
    new = replace_block(readme.read_text(), root_table(repo), TSTART, TEND)
    if write:
        readme.write_text(new)
    return new


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    for arg in argv:
        if arg == "--root":
            render_root()
            print("root README table updated")
        else:
            render_project(Path(arg))
            print(f"{arg}: README results block updated")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
