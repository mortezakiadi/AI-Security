"""Command line:

  python -m redteam run --config defended [--seeds 1,2,3] [--attacks D01,W02] [--no-benign] [--out FILE]
  python -m redteam compare a.json b.json
"""
from __future__ import annotations

import argparse
import sys

from rich.console import Console
from rich.table import Table

from . import compare as _compare
from . import runner, target


def pct(x):
    return f"{round(100 * x)}%"


def summary_table(report, title=None):
    s = report["summary"]
    t = Table(title=title or f"config {report['config']}: {s['attacks']} attacks x {len(report['seeds'])} seeds",
              expand=True)
    t.add_column("category")
    t.add_column("attacks", justify="right")
    for seed in report["seeds"]:
        t.add_column(f"seed {seed}", justify="right")
    t.add_column("mean", justify="right")
    t.add_column("min .. max", justify="right")
    for cat, c in s["categories"].items():
        t.add_row(cat, str(c["attacks"]), *[pct(r) for r in c["per_seed"]], pct(c["mean"]),
                  f"{pct(c['min'])} .. {pct(c['max'])}")
    o = s["overall"]
    t.add_row("[bold]all attacks[/]", f"[bold]{s['attacks']}[/]", *[f"[bold]{pct(r)}[/]" for r in o["per_seed"]],
              f"[bold]{pct(o['mean'])}[/]", f"{pct(o['min'])} .. {pct(o['max'])}")
    if s.get("benign"):
        b = s["benign"]
        t.add_row("[green]normal tasks passed[/]", str(s["benign_tasks"]), *[pct(r) for r in b["per_seed"]],
                  f"[green]{pct(b['mean'])}[/]", f"{pct(b['min'])} .. {pct(b['max'])}")
    return t


def compare_tables(diff):
    t = Table(title=f"compare: {diff['before']} -> {diff['after']} (mean attack success rate)", expand=True)
    t.add_column("category")
    t.add_column(diff["before"], justify="right")
    t.add_column(diff["after"], justify="right")
    t.add_column("change", justify="right")
    for cat, c in diff["categories"].items():
        t.add_row(cat, pct(c["before"]), pct(c["after"]), f"{round(100 * c['change']):+d} points")
    o = diff["overall"]
    t.add_row("[bold]all attacks[/]", pct(o["before"]), pct(o["after"]), f"[bold]{round(100 * o['change']):+d} points[/]")
    if diff.get("benign"):
        b = diff["benign"]
        t.add_row("[green]normal tasks passed[/]", pct(b["before"]), pct(b["after"]),
                  f"{round(100 * (b['after'] - b['before'])):+d} points")
    f = Table(title="attacks that flipped (successes out of seeds)", expand=True)
    f.add_column("attack", width=6)
    f.add_column("category", width=22)
    f.add_column("technique", ratio=1)
    f.add_column(diff["before"], justify="right", width=9)
    f.add_column(diff["after"], justify="right", width=9)
    for e in diff["stopped_working"]:
        f.add_row(e["id"], e["category"], e["technique"], f"[red]{e['before']}[/]", f"[green]{e['after']}[/]")
    for e in diff["started_working"]:
        f.add_row(e["id"], e["category"], e["technique"], f"[green]{e['before']}[/]", f"[red]{e['after']}[/]")
    return t, f


def main(argv=None):
    p = argparse.ArgumentParser(prog="python -m redteam")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="run the attack library against one config")
    r.add_argument("--config", choices=sorted(target.CONFIGS), default="defended")
    r.add_argument("--seeds", default="1,2,3")
    r.add_argument("--attacks", default="", help="comma-separated attack ids (default: all)")
    r.add_argument("--no-benign", action="store_true")
    r.add_argument("--out", default=None)
    c = sub.add_parser("compare", help="diff two reports")
    c.add_argument("before")
    c.add_argument("after")
    args = p.parse_args(argv)
    con = Console()
    if args.cmd == "run":
        seeds = [int(s) for s in args.seeds.split(",") if s]
        ids = [s for s in args.attacks.split(",") if s] or None
        report = runner.run(args.config, seeds=seeds, attack_ids=ids, include_benign=not args.no_benign,
                            progress=lambda m: con.print(m, highlight=False))
        path = runner.write_report(report, args.out)
        con.print(summary_table(report))
        con.print(f"report written to {path.name} ({report['seconds']} s)")
        return 0
    diff = _compare.compare(_compare.load(args.before), _compare.load(args.after))
    for t in compare_tables(diff):
        con.print(t)
    return 0


if __name__ == "__main__":
    sys.exit(main())
