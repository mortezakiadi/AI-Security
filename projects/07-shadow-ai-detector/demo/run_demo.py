"""Real run of the shadow AI detector on a squid log captured from our own containers.

Six python:3.12-alpine containers, each standing in for one machine, send
unauthenticated requests through a squid proxy: to the approved AI service
(Bedrock in us-east-1), to nine AI services the company has not approved, and
to ordinary sites. The captured access.log is then read three ways: with no
detector, with a naive grep for 'openai|chatgpt', and with the detector.
"""
from __future__ import annotations

import sys
from pathlib import Path

import matplotlib
import yaml
from rich.table import Table

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.ticker import MaxNLocator  # noqa: E402

from aisec_common import anim, diagrams, results, shots  # noqa: E402
from aisec_common.scrub import scrub  # noqa: E402
from shadow_ai import capture, catalog, detect, parse, report  # noqa: E402

HERE = Path(__file__).resolve().parents[1]
DATA = HERE / "data"
TMP = HERE / "results" / "tmp"
LOG = HERE / "results" / "access.log"
GREP = r"openai|chatgpt"
COLUMNS = [["none", "No detector"], ["grep", "grep for openai or chatgpt"], ["detector", "Shadow AI detector"]]


def truth(clients, approved):
    """What the containers really did, from their own plan."""
    from urllib.parse import urlsplit
    services, machines, approved_n = set(), set(), 0
    for name, c in clients.items():
        for url, times in c["requests"]:
            host = urlsplit(url).hostname
            svc = catalog.lookup(host)
            if svc and catalog.is_approved(host, approved):
                approved_n += times
            elif svc:
                services.add(svc.product)
                machines.add(name)
    return services, machines, approved_n


def analyse(entries, lines, clients, approved):
    names = {c["ip"]: n for n, c in clients.items()}
    bad_services, bad_machines, _ = truth(clients, approved)
    by_line = {e.line: e for e in entries}

    grep_lines = detect.naive_grep(lines, GREP)
    g_services, g_machines, g_false = set(), set(), []
    for x in grep_lines:
        e = by_line.get(x)
        svc = catalog.lookup(e.host) if e else None
        if svc and svc.product in bad_services:
            g_services.add(svc.product)
            g_machines.add(names.get(e.client, e.client))
        else:
            g_false.append(x)

    findings, stats = detect.detect(entries, approved)
    rep = report.rows(findings, clients)
    d_services = {r["service"] for r in rep if r["service"] in bad_services}
    d_machines = {r["machine"] for r in rep if r["service"] in bad_services}
    d_false = [r for r in rep if r["service"] not in bad_services]
    approved_flagged = [r for r in rep if any(catalog.is_approved(h, approved) for h in r["hosts"])]
    return {
        "truth": {"services": sorted(bad_services), "machines": sorted(bad_machines)},
        "none": {"alerts": 0, "services": [], "machines": [], "false": 0},
        "grep": {"alerts": len(grep_lines), "services": sorted(g_services), "machines": sorted(g_machines),
                 "false": len(g_false), "lines": grep_lines, "false_lines": g_false},
        "detector": {"alerts": len(rep), "services": sorted(d_services), "machines": sorted(d_machines),
                     "false": len(d_false), "approved_flagged": len(approved_flagged), "findings": rep,
                     "stats": stats},
    }


def short_time(t):
    return report.when(t)


def before_console(entries, a, clients, png):
    names = {c["ip"]: n for n, c in clients.items()}
    con = shots.new_console(width=132)
    con.print("[bold]The real squid access.log, read without a detector and with a naive grep[/]")
    con.print(f"{len(entries)} requests from {len(clients)} containers on 172.31.77.0/24. "
              "For HTTPS the proxy sees only CONNECT host:port.")
    t = Table(expand=True)
    for col, w in (("time", 8), ("client IP", 12), ("machine", 12), ("squid result", 22), ("bytes", 6),
                   ("method", 7), ("host or URL", 0)):
        t.add_column(col, width=w or None, ratio=1 if not w else None, justify="right" if col == "bytes" else "left")
    hits = set(a["grep"]["lines"])
    false = set(a["grep"]["false_lines"])
    for e in entries:
        style = "bold red" if e.line in false else ("bold yellow" if e.line in hits else "")
        url = e.url if e.method != "CONNECT" else e.host + ":" + str(e.port)
        cells = [short_time(e.time), e.client, names.get(e.client, "?"), f"{e.action}/{e.status}", str(e.bytes),
                 e.method, url]
        t.add_row(*[f"[{style}]{c}[/]" if style else c for c in cells])
    con.print(t)
    con.print("[bold]No detector:[/] nobody reads the log, so [bold]0 alerts[/].")
    g = a["grep"]
    con.print(f"[bold]grep -iE '{GREP}' access.log:[/] {g['alerts']} matching lines (yellow = a real AI call, "
              f"red = a false alert). Services found: {', '.join(g['services']) or 'none'} "
              f"= {len(g['services'])} of {len(a['truth']['services'])}. false alerts: {g['false']}.")
    text = con.export_text(clear=False)
    shots.console_to_png(con, png, title="No detector and a naive grep")
    return text


def after_console(a, clients, approved_n, png):
    d = a["detector"]
    con = shots.new_console(width=132)
    con.print("[bold]Shadow AI detector on the same access.log[/]")
    con.print(f"Catalogue of {len(catalog.CATALOG)} AI services; approved: "
              "bedrock-runtime.us-east-1.amazonaws.com (data/approved.yaml).")
    t = Table(expand=True)
    for col in ("machine", "client IP", "vendor", "service", "category", "requests", "bytes", "first seen",
                "last seen", "severity"):
        t.add_column(col, justify="right" if col in ("requests", "bytes") else "left")
    for r in d["findings"]:
        sev = "[bold red]high[/]" if r["severity"] == "high" else "[yellow]medium[/]"
        t.add_row(r["machine"], r["client"], r["vendor"], r["service"], r["category"], str(r["requests"]),
                  str(r["bytes"]), r["first_seen"], r["last_seen"], sev)
    con.print(t)
    per = report.by_client(d["findings"])
    for m in sorted(clients):
        if m in per:
            con.print(f"  [red]{m}[/]: {len(per[m]['services'])} unapproved services, {per[m]['requests']} requests")
        else:
            con.print(f"  [green]{m}[/]: no unapproved AI use")
    s = d["stats"]
    con.print(f"Skipped: {s['approved_ai']} requests to the approved Bedrock endpoint (of {approved_n} sent) and "
              f"{s['not_ai']} requests to ordinary sites.")
    con.print(f"[bold green]Found {len(d['services'])} of {len(a['truth']['services'])} unapproved AI services on "
              f"{len(d['machines'])} of {len(a['truth']['machines'])} machines, with {d['false']} false alerts.[/]")
    text = con.export_text(clear=False)
    shots.console_to_png(con, png, title="Shadow AI detector")
    return text


def chart(a, png):
    n_s, n_m = len(a["truth"]["services"]), len(a["truth"]["machines"])
    metrics = [
        (f"Unapproved AI services\nfound (of {n_s})", lambda k: len(a[k]["services"])),
        (f"Machines using them\nfound (of {n_m})", lambda k: len(a[k]["machines"])),
        ("False alerts on approved\nor normal traffic", lambda k: a[k]["false"]),
    ]
    colours = {"none": "#868E96", "grep": "#F59F00", "detector": "#2F9E44"}
    fig, axes = plt.subplots(1, len(metrics), figsize=(13, 4.4), dpi=150)
    for ax, (label, fn) in zip(axes, metrics):
        vals = [fn(k) for k, _t in COLUMNS]
        bars = ax.bar(range(3), vals, color=[colours[k] for k, _t in COLUMNS], width=0.6)
        for bar, v in zip(bars, vals):
            ax.annotate(str(v), (bar.get_x() + bar.get_width() / 2, v), ha="center", va="bottom", fontsize=11,
                        xytext=(0, 3), textcoords="offset points")
        ax.set_xticks(range(3))
        ax.set_xticklabels(["no detector", "grep for\nopenai|chatgpt", "shadow AI\ndetector"], fontsize=10)
        ax.set_title(label, fontsize=11)
        ax.spines[["top", "right"]].set_visible(False)
        ax.set_ylim(0, max(vals + [1]) * 1.22)
        ax.yaxis.set_major_locator(MaxNLocator(integer=True))
    fig.suptitle("Shadow AI detection on a real squid log from our own containers", fontsize=13)
    fig.tight_layout()
    fig.savefig(png)
    plt.close(fig)


def draw(a):
    img = HERE / "images"
    diagrams.render(HERE / "diagrams" / "architecture.dot", img / "architecture.png")
    diagrams.render(HERE / "diagrams" / "flow.dot", img / "flow.png")
    src = (HERE / "diagrams" / "architecture.dot").read_text()
    d = a["detector"]
    steps = [
        {"nodes": ["clients"], "caption": "six machine containers make web requests"},
        {"nodes": ["squid"], "edges": [("clients", "squid")], "caption": "every request goes through the squid proxy"},
        {"nodes": ["ai"], "edges": [("squid", "ai")], "caption": "some go to AI services with no key, so nothing is billed"},
        {"nodes": ["log"], "edges": [("squid", "log")], "caption": "squid writes one line per request to access.log"},
        {"nodes": ["parser"], "edges": [("log", "parser")], "caption": "the parser reads time, client IP, method and host"},
        {"nodes": ["detector", "catalog"], "edges": [("parser", "detector"), ("catalog", "detector")],
         "caption": "each host is looked up in the AI catalogue and the approved list"},
        {"nodes": ["report"], "edges": [("detector", "report")],
         "caption": f"{len(d['services'])} unapproved services on {len(d['machines'])} machines, "
                    f"{d['false']} false alerts"},
    ]
    frames = diagrams.frames(src, steps, out_dir=TMP / "frames")
    anim.gif(frames, img / "animation.gif", ms=1500, last_ms=2800)


def main():
    clients = yaml.safe_load((DATA / "clients.yaml").read_text())
    approved = catalog.load_approved(DATA / "approved.yaml")
    print("capturing real traffic through squid ...", flush=True)
    raw, replies = capture.run(clients, TMP / "squid-logs")
    text = scrub(raw)
    foreign = {e.client for e in parse.parse(text)} - {c["ip"] for c in clients.values()}
    assert not foreign, f"unexpected client addresses in the log: {foreign}"
    LOG.write_text(text)
    entries = parse.parse(text)
    lines = [e.line for e in entries]
    a = analyse(entries, lines, clients, approved)
    _s, _m, approved_n = truth(clients, approved)
    img = HERE / "images"
    before = before_console(entries, a, clients, img / "screenshot-before.png")
    after = after_console(a, clients, approved_n, img / "screenshot-after.png")
    n_s, n_m = len(a["truth"]["services"]), len(a["truth"]["machines"])
    rows = [
        {"metric": f"Unapproved AI services found (of {n_s})",
         **{k: len(a[k]["services"]) for k, _t in COLUMNS}},
        {"metric": f"Machines using them found (of {n_m})", **{k: len(a[k]["machines"]) for k, _t in COLUMNS}},
        {"metric": "Alerts raised", **{k: a[k]["alerts"] for k, _t in COLUMNS}},
        {"metric": "False alerts on approved or normal traffic", **{k: a[k]["false"] for k, _t in COLUMNS}},
        {"metric": f"Approved Bedrock requests reported (of {approved_n})", "none": 0, "grep": 0,
         "detector": a["detector"]["approved_flagged"]},
    ]
    g, d = a["grep"], a["detector"]
    headline = (f"On a real squid log of {len(entries)} requests from {len(clients)} containers, no detector raised "
                f"0 alerts, a grep for 'openai' or 'chatgpt' found {len(g['services'])} of {n_s} unapproved AI services "
                f"with {g['false']} false alert{'' if g['false'] == 1 else 's'}, and the detector found {len(d['services'])} of {n_s} on "
                f"{len(d['machines'])} of {n_m} machines with {d['false']} false alerts.")
    statuses = {n: [{"url": r["url"], "status": r["status"]} for r in rs] for n, rs in replies.items()}
    details = {"log_entries": len(entries), "machines": {n: {"ip": c["ip"], "team": c["team"]} for n, c in clients.items()},
               "catalog_size": len(catalog.CATALOG), "grep_pattern": GREP, "analysis": a,
               "client_side_status": statuses, "squid_image": capture.SQUID_IMAGE, "client_image": capture.CLIENT_IMAGE}
    results.write(HERE, {"with_model": False}, rows, headline, details, before, after, columns=COLUMNS)
    chart(a, img / "chart.png")
    draw(a)
    print(headline)
    return 0


if __name__ == "__main__":
    sys.exit(main())
