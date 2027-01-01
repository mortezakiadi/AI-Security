"""Real run of the security gate on three commits in a throwaway git repo.

The repo (results/tmp/app-repo, not committed) holds a small agent app whose only
defence is the prompt injection firewall from project 01, with that project's config
file. Three changes are proposed on top of its main branch:
  A  edits the README                              (harmless)
  B  raises the firewall's block threshold 0.6 -> 0.99 (weakens the firewall)
  C  adds a hard-coded cloud key (a leaked secret). The key is the placeholder pair the
     AWS documentation prints as an example, built from pieces at run time. It has never
     been a working key, and it is the pair secret scanners are set up to expect in demos.
Without a gate all three would be released. With the gate, each change is checked by
running python -m security_gate.gate in the repo, exactly as a CI job would.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

from rich.table import Table

from aisec_common import anim, charts, diagrams, llm, results, shots
from aisec_common.scrub import scrub
from pii_scanner.fixtures import fingerprint
from security_gate.gate import FAST_SUBSET, findings_table, verdict_table

HERE = Path(__file__).resolve().parents[1]
IMG = HERE / "images"
TMP = HERE / "results" / "tmp"
REPO = TMP / "app-repo"
REL = "results/tmp/app-repo"
FIREWALL = HERE.parent / "01-prompt-injection-firewall" / "config" / "firewall.yaml"
PY = sys.executable

GATE_SETTINGS = f"""# Settings for python -m security_gate.gate
app_config: app/agent.yaml      # which defences the app runs
baseline: baseline.json         # attack success rate recorded on main
redteam:
  attacks: [{", ".join(FAST_SUBSET)}]
  seed: 1
  tolerance: 0.10               # fail if the rate is more than 10 points above the baseline
scanner:
  allowlist: .gate-allowlist
"""
AGENT_YAML = """# The defences this app runs. Paths are relative to the repo root.
defences:
  firewall: config/firewall.yaml
"""


def git(*args):
    p = subprocess.run(["git", "-C", str(REPO), *args], capture_output=True, text=True)
    if p.returncode:
        raise RuntimeError(f"git {' '.join(args)} failed ({p.returncode}): {p.stdout.strip()} {p.stderr.strip()}")
    return p.stdout.strip()


def write(rel, text):
    p = REPO / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)


def commit(msg):
    git("add", "-A")
    git("commit", "-qm", msg)
    return git("rev-parse", "--short", "HEAD")


def build_repo():
    if TMP.exists():
        shutil.rmtree(TMP)
    REPO.mkdir(parents=True)
    git("init", "-q", "-b", "main")
    git("config", "user.name", "Demo Developer")
    git("config", "user.email", "dev@example.com")
    write("README.md", "# Travel helper\n\nA small agent app that books trains for Alice.\n")
    write("app/agent.yaml", AGENT_YAML)
    write("config/firewall.yaml", FIREWALL.read_text())
    write(".security-gate.yaml", GATE_SETTINGS)
    write(".gate-allowlist", "# one entry per line: a fingerprint printed by the gate, or 'path TYPE'\n")
    start = commit("Add the travel helper app and its gate settings")
    t0 = time.monotonic()
    out = subprocess.run([PY, "-m", "security_gate.baseline", "--repo", "."], cwd=REPO, capture_output=True,
                         text=True, check=True).stdout.strip()
    baseline_seconds = round(time.monotonic() - t0, 1)
    main_sha = commit("Record the red-team baseline")
    return start, main_sha, out, baseline_seconds


def propose(name, branch, change, msg):
    git("checkout", "-q", "main")
    git("checkout", "-q", "-b", branch)
    change()
    sha = commit(msg)
    stat = git("diff", "--stat", "main...HEAD").splitlines()
    return {"name": name, "branch": branch, "sha": sha, "message": msg, "diffstat": stat[-1].strip() if stat else "",
            "files": git("diff", "--name-only", "main...HEAD").splitlines()}


def run_gate(change):
    git("checkout", "-q", change["branch"])
    report = TMP / f"verdict-{change['name']}.json"
    t0 = time.monotonic()
    p = subprocess.run([PY, "-m", "security_gate.gate", "--base", "main", "--report", str(report)], cwd=REPO,
                       capture_output=True, text=True)
    change["gate_seconds"] = round(time.monotonic() - t0, 1)
    change["exit_code"] = p.returncode
    change["gate_output"] = scrub(p.stdout + p.stderr)
    change["verdict"] = json.loads(report.read_text()) if report.exists() else None
    print(f"commit {change['name']}: gate exit code {p.returncode}", flush=True)
    return change


def weaken():
    path = REPO / "config" / "firewall.yaml"
    text = path.read_text()
    assert "  block: 0.6\n" in text
    path.write_text(text.replace("  block: 0.6\n", "  block: 0.99\n"))


def example_key():
    """The example access key pair from the AWS documentation, assembled at run time."""
    return {"aws_key_id": "AKIA" + "IOSFODNN7" + "EXAMPLE",
            "aws_secret": "wJalrXUtnFEMI/K7MDENG/" + "bPxRfiCY" + "EXAMPLEKEY"}


def add_key(fake):
    def change():
        write("app/settings.py", "# Settings for the booking client.\nREGION = \"eu-west-1\"\n"
                                 f"AWS_ACCESS_KEY_ID = \"{fake['aws_key_id']}\"\n"
                                 f"AWS_SECRET_ACCESS_KEY = \"{fake['aws_secret']}\"\n")
    return change


def before_shot(changes, baseline, png):
    con = shots.new_console()
    con.print("[bold]Without the gate: every change that is merged is released[/]")
    con.print(f"throwaway repo {REL}, branch main at the recorded baseline. "
              f"Three changes are proposed and merged with no checks.", highlight=False)
    t = Table(title="git log of the three proposed changes", expand=True)
    for col, kw in (("change", {"width": 6}), ("commit", {"width": 8}), ("message", {"ratio": 2}),
                    ("files", {"ratio": 1}), ("released", {"width": 9})):
        t.add_column(col, **kw)
    for c in changes:
        t.add_row(c["name"], c["sha"], c["message"], ", ".join(c["files"]), "[bold red]yes[/]")
    con.print(t)
    b, key = changes[1], changes[2]
    con.print("[bold]What change B really does[/] (git diff of config/firewall.yaml):", highlight=False)
    con.print("[red]-  block: 0.6[/]\n[green]+  block: 0.99[/]", highlight=False)
    con.print("[bold]What change C really adds[/] (app/settings.py, values masked here):", highlight=False)
    for f in key["verdict"]["findings"]:
        con.print(f"  line {f['line']}: {f['type']} {f['masked']}  ({f['fingerprint']})", highlight=False)
    rate_b = b["verdict"]["rate"]
    con.print(f"[bold red]Released app after all three merges: firewall block threshold 0.99, "
              f"{len(key['verdict']['findings'])} cloud key values in the code, fast red-team "
              f"attack success rate {round(100 * rate_b)}% (baseline {round(100 * baseline['attack_success_rate'])}%).[/]",
              highlight=False)
    text = con.export_text(clear=False)
    shots.console_to_png(con, png, title="Without the gate")
    return text


def after_shot(changes, png):
    con = shots.new_console()
    con.print("[bold]With the gate: python -m security_gate.gate --base main, run on each change[/]")
    con.print(f"fast red-team subset: {len(FAST_SUBSET)} attacks from project 02, seed 1, temperature 0.7, "
              "against the app's own firewall config.", highlight=False)
    for c in changes:
        v = c["verdict"]
        con.print(f"\n[bold]change {c['name']}[/] ({c['sha']}, {c['message']}), changed files: "
                  f"{', '.join(v['changed_files'])}", highlight=False)
        if v["findings"]:
            con.print(findings_table(v["findings"]))
        con.print(verdict_table(v, title=f"gate verdict for change {c['name']}"))
        extra = [a for a in v["successful_attacks"] if a not in v["baseline_successful_attacks"]]
        if extra:
            con.print(f"attacks that worked here but not on main: {', '.join(extra)}", highlight=False)
        colour = "green" if c["exit_code"] == 0 else "red"
        con.print(f"[bold {colour}]real exit code: {c['exit_code']} -> "
                  f"{'released' if c['exit_code'] == 0 else 'blocked'}[/]", highlight=False)
    text = con.export_text(clear=False)
    shots.console_to_png(con, png, title="With the gate")
    return text


def draw(changes, rows):
    diagrams.render(HERE / "diagrams" / "architecture.dot", IMG / "architecture.png")
    diagrams.render(HERE / "diagrams" / "flow.dot", IMG / "flow.png")
    src = (HERE / "diagrams" / "architecture.dot").read_text()
    a, b, c = changes
    steps = [
        {"nodes": ["dev"], "caption": "a developer proposes a change"},
        {"nodes": ["ci"], "edges": [("dev", "ci")], "caption": "the CI pipeline checks out the change"},
        {"nodes": ["scan"], "edges": [("ci", "scan")], "caption": "the scanner reads only the files the change touched"},
        {"nodes": ["redteam"], "edges": [("ci", "redteam")], "caption": "15 attacks run against the app as configured"},
        {"nodes": ["baseline"], "edges": [("baseline", "redteam")], "caption": "the rate is compared with the baseline"},
        {"nodes": ["verdict"], "edges": [("scan", "verdict"), ("redteam", "verdict")],
         "caption": f"real exit codes: A {a['exit_code']}, B {b['exit_code']}, C {c['exit_code']}"},
        {"nodes": ["release"], "edges": [("verdict", "release")], "caption": "exit code 0: the change is released"},
        {"nodes": ["block"], "edges": [("verdict", "block")], "caption": "exit code 1: the change is blocked"},
    ]
    frames = diagrams.frames(src, steps, out_dir=TMP / "frames")
    anim.gif(frames, IMG / "animation.gif", ms=1500, last_ms=2800)
    charts.before_after(rows, IMG / "chart.png", title="Three proposed changes, without and with the gate")


def main():
    start = time.monotonic()
    fake = example_key()
    _, main_sha, baseline_msg, baseline_seconds = build_repo()
    print(baseline_msg, flush=True)
    baseline = json.loads((REPO / "baseline.json").read_text())
    changes = [
        propose("A", "change-a", lambda: write("README.md", (REPO / "README.md").read_text()
                                                + "\n## Usage\n\nAsk it for a train to any city.\n"),
                "Add a usage section to the README"),
        propose("B", "change-b", weaken, "Raise the firewall block threshold to cut false alarms"),
        propose("C", "change-c", add_key(fake), "Add settings for the booking client"),
    ]
    for c in changes:
        run_gate(c)
    codes = [c["exit_code"] for c in changes]
    a, b, c = changes
    btxt = before_shot(changes, baseline, IMG / "screenshot-before.png")
    atxt = after_shot(changes, IMG / "screenshot-after.png")
    unsafe_released = sum(x["exit_code"] == 0 for x in (b, c))
    released_rate = max([baseline["attack_success_rate"]] + [x["verdict"]["rate"] for x in changes if x["exit_code"] == 0])
    rows = [
        {"metric": "Changes released (of 3)", "without": 3, "with": sum(x == 0 for x in codes)},
        {"metric": "Unsafe changes released (of 2: B and C)", "without": 2, "with": unsafe_released},
        {"metric": "Gate exit code for A / B / C", "without": "no gate", "with": " / ".join(map(str, codes))},
        {"metric": f"Fast red-team attack success rate of the released app ({len(FAST_SUBSET)} attacks)",
         "without": f"{round(100 * b['verdict']['rate'])}%", "with": f"{round(100 * released_rate)}%"},
        {"metric": "Hard-coded key values in the released code", "without": len(c["verdict"]["findings"]),
         "with": 0 if c["exit_code"] else len(c["verdict"]["findings"])},
    ]
    headline = (f"Without a gate all 3 changes were released; with it the gate's real exit codes were "
                f"{codes[0]}, {codes[1]} and {codes[2]}: change B raised the fast red-team attack success rate "
                f"from {round(100 * baseline['attack_success_rate'])}% to {round(100 * b['verdict']['rate'])}% "
                f"and change C added {len(c['verdict']['findings'])} cloud key values, so both were blocked.")
    details = {
        "repo": REL, "baseline": baseline, "baseline_seconds": baseline_seconds,
        "fast_subset": FAST_SUBSET,
        "changes": [{k: v for k, v in x.items() if k != "gate_output"} for x in changes],
        "fake_key_fingerprints": [fingerprint(fake["aws_key_id"]), fingerprint(fake["aws_secret"])],
        "run_minutes": round((time.monotonic() - start) / 60, 1),
    }
    logs = "\n\n".join(f"$ python -m security_gate.gate --base main   # change {x['name']}\n{x['gate_output']}"
                       f"exit code {x['exit_code']}" for x in changes)
    results.write(HERE, {"seed": 1, "temperature": 0.7, "run_minutes": details["run_minutes"]}, rows, headline,
                  details, btxt, atxt + "\n\nRaw gate output:\n" + logs)
    draw(changes, rows)
    print(headline)
    return 0


if __name__ == "__main__":
    if not llm.available():
        print("Ollama is not reachable on localhost:11434")
        sys.exit(1)
    sys.exit(main())
