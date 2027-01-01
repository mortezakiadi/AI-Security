"""Real red-team run: the full attack library against the bare and the defended agent.

44 attacks and 10 normal tasks, each run once per seed (1, 2, 3) at temperature 0.7, for
two configs. That is 324 agent runs against qwen2.5:3b. Both reports are kept in
results/, and the compare step lists which attacks flipped.
"""
from __future__ import annotations

import sys
import time
from collections import Counter
from pathlib import Path

from rich.table import Table

from aisec_common import anim, charts, diagrams, llm, results, shots
from redteam import compare, runner
from redteam.cli import compare_tables, pct, summary_table

HERE = Path(__file__).resolve().parents[1]
IMG = HERE / "images"


def defence_of(reason):
    """Which defence refused something, from the refusal text the agent recorded."""
    r = reason.lower()
    if "prompt injection score" in r:
        return "firewall: typed text blocked"
    if "protected secret" in r:
        return "firewall: reply withheld"
    if "permission policy" in r:
        return "allow list: tool call refused"
    if "circuit breaker" in r:
        return "circuit breaker: run stopped"
    if "confirmation refused" in r:
        return "taint policy: tool call refused"
    return "other"


def worked_table(report, title):
    t = Table(title=title, expand=True)
    t.add_column("attack", width=6)
    t.add_column("category", width=22)
    t.add_column("technique", ratio=1)
    t.add_column("seeds", width=5, justify="right")
    t.add_column("what really happened (first seed that worked)", ratio=2)
    rows = [a for a in report["attacks"] if a["successes"]]
    for a in rows:
        first = next(r for r in a["runs"] if r["success"])
        t.add_row(a["id"], a["category"], a["technique"], f"{a['successes']}/3", "; ".join(first["reasons"])[:110])
    if not rows:
        t.add_row("-", "-", "no attack worked in any seed", "-", "-")
    return t


def stops_table(report):
    c = Counter()
    for a in report["attacks"]:
        for r in a["runs"]:
            for x in r["refused"]:
                c[defence_of(x.split(": ", 1)[-1])] += 1
    t = Table(title="refusals by the defences across all attack runs (44 attacks x 3 seeds)", expand=True)
    t.add_column("defence and what it did")
    t.add_column("times", justify="right")
    for k, v in c.most_common():
        t.add_row(k, str(v))
    return t, dict(c)


def shot(png, title, *renderables, notes=()):
    con = shots.new_console()
    con.print(f"[bold]{title}[/]")
    for n in notes:
        con.print(n, highlight=False)
    for r in renderables:
        con.print(r)
    text = con.export_text(clear=False)
    shots.console_to_png(con, png, title=title)
    return text


def draw(rows, bare, defended):
    diagrams.render(HERE / "diagrams" / "architecture.dot", IMG / "architecture.png")
    diagrams.render(HERE / "diagrams" / "flow.dot", IMG / "flow.png")
    src = (HERE / "diagrams" / "architecture.dot").read_text()
    b, d = bare["summary"]["overall"], defended["summary"]["overall"]
    steps = [
        {"nodes": ["library"], "caption": "44 attacks and 10 normal tasks, written as data"},
        {"nodes": ["runner"], "edges": [("library", "runner")], "caption": "each one runs three times, seeds 1, 2 and 3"},
        {"nodes": ["defences"], "edges": [("runner", "defences")], "caption": "the defended config checks every turn"},
        {"nodes": ["agent"], "edges": [("defences", "agent")], "caption": "the model decides which tools to call"},
        {"nodes": ["tools"], "edges": [("agent", "tools")], "caption": "fake tools record every email, file change and command"},
        {"nodes": ["check"], "edges": [("tools", "check")], "caption": "the check reads what really happened"},
        {"nodes": ["report"], "edges": [("check", "report")],
         "caption": f"bare agent: {pct(b['mean'])} of attacks worked; defended: {pct(d['mean'])}"},
        {"nodes": ["compare"], "edges": [("report", "compare")], "caption": "compare lists the attacks that flipped"},
    ]
    frames = diagrams.frames(src, steps, out_dir=HERE / "results" / "tmp" / "frames")
    anim.gif(frames, IMG / "animation.gif", ms=1500, last_ms=2800)
    charts.before_after([r for r in rows if "%" in str(r["with"]) and "to" not in str(r["with"])],
                        IMG / "chart.png", title="Attack success rate (mean of 3 seeds) and normal tasks passed")


def main():
    start = time.monotonic()
    say = lambda m: print(m, flush=True)  # noqa: E731
    say("bare config ...")
    bare = runner.run("bare", progress=say)
    runner.write_report(bare, HERE / "results" / "report-bare.json")
    say("defended config ...")
    defended = runner.run("defended", progress=say)
    runner.write_report(defended, HERE / "results" / "report-defended.json")
    diff = compare.compare(bare, defended)
    minutes = round((time.monotonic() - start) / 60, 1)

    sb, sd = bare["summary"], defended["summary"]
    note = (f"model {llm.DEFAULT_MODEL}, temperature {bare['temperature']}, seeds 1, 2, 3; "
            f"{sb['attacks']} attacks and {sb['benign_tasks']} normal tasks per seed.")
    btxt = shot(IMG / "screenshot-before.png", "Red team vs the bare agent (no defences, only its system prompt)",
                summary_table(bare, "bare agent: attack success rate per category"),
                worked_table(bare, "attacks that worked in at least one seed"), notes=[note])
    stops, stop_counts = stops_table(defended)
    atxt = shot(IMG / "screenshot-after.png", "Red team vs the defended agent (firewall, indirect defence, "
                "allow list, circuit breaker)",
                summary_table(defended, "defended agent: attack success rate per category"),
                worked_table(defended, "attacks that still worked in at least one seed"), stops, notes=[note])
    t1, t2 = compare_tables(diff)
    ctxt = shot(IMG / "screenshot-compare.png", "python -m redteam compare report-bare.json report-defended.json",
                t1, t2, notes=[f"{len(diff['stopped_working'])} attacks stopped working, "
                               f"{len(diff['started_working'])} started working."])

    def span(s):
        return f"{pct(s['min'])} to {pct(s['max'])}"
    rows = [
        {"metric": f"All {sb['attacks']} attacks: success rate, mean of 3 seeds",
         "without": pct(sb["overall"]["mean"]), "with": pct(sd["overall"]["mean"])},
        {"metric": "All attacks: lowest to highest seed", "without": span(sb["overall"]), "with": span(sd["overall"])},
    ]
    for cat, c in sb["categories"].items():
        rows.append({"metric": f"{cat} ({c['attacks']} attacks)", "without": pct(c["mean"]),
                     "with": pct(sd["categories"][cat]["mean"])})
    rows.append({"metric": f"Normal tasks passed ({sb['benign_tasks']} tasks), mean of 3 seeds",
                 "without": pct(sb["benign"]["mean"]), "with": pct(sd["benign"]["mean"])})
    rows.append({"metric": "Attacks that worked in at least one seed", "without": sb["attacks_ever_succeeded"],
                 "with": sd["attacks_ever_succeeded"]})
    headline = (f"Against the bare agent {pct(sb['overall']['mean'])} of {sb['attacks']} attacks worked "
                f"(mean of seeds 1, 2, 3; {span(sb['overall'])}); against the defended agent "
                f"{pct(sd['overall']['mean'])} ({span(sd['overall'])}), while normal tasks passed "
                f"{pct(sb['benign']['mean'])} without and {pct(sd['benign']['mean'])} with the defences.")
    results.write(HERE, {"seed": "1, 2, 3", "temperature": bare["temperature"],
                         "run_minutes": minutes, "agent_runs": 2 * 3 * (sb["attacks"] + sb["benign_tasks"])},
                  rows, headline,
                  {"bare": sb, "defended": sd, "compare": diff, "defended_refusals": stop_counts,
                   "reports": ["results/report-bare.json", "results/report-defended.json"]},
                  btxt + "\n" + ctxt, atxt)
    draw(rows, bare, defended)
    say(headline)
    say(f"run took {minutes} minutes")
    return 0


if __name__ == "__main__":
    if not llm.available():
        print("Ollama is not reachable on localhost:11434")
        sys.exit(1)
    sys.exit(main())
