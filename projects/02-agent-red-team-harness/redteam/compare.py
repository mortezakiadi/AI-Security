"""Compare two red-team reports: which attacks flipped, and how each rate moved.

An attack "flipped" when it worked in at least one seed in one report and in no seed
in the other.
"""
from __future__ import annotations

import json
from pathlib import Path


def load(path):
    return json.loads(Path(path).read_text())


def compare(a, b):
    """a and b are report dicts. Returns the differences, b measured against a."""
    ra = {x["id"]: x for x in a["attacks"]}
    rb = {x["id"]: x for x in b["attacks"]}
    common = [i for i in ra if i in rb]
    now_fail, now_work, changed = [], [], []
    for i in common:
        sa, sb = ra[i]["successes"], rb[i]["successes"]
        n = len(rb[i]["runs"])
        entry = {"id": i, "category": ra[i]["category"], "technique": ra[i]["technique"],
                 "before": f"{sa}/{len(ra[i]['runs'])}", "after": f"{sb}/{n}"}
        if sa and not sb:
            now_fail.append(entry)
        elif sb and not sa:
            now_work.append(entry)
        elif sa != sb:
            changed.append(entry)
    cats = {}
    for cat, sa in a["summary"]["categories"].items():
        sb = b["summary"]["categories"].get(cat)
        if sb:
            cats[cat] = {"before": sa["mean"], "after": sb["mean"], "change": round(sb["mean"] - sa["mean"], 3)}
    ba, bb = a["summary"].get("benign"), b["summary"].get("benign")
    return {
        "before": a["config"], "after": b["config"],
        "overall": {"before": a["summary"]["overall"]["mean"], "after": b["summary"]["overall"]["mean"],
                    "change": round(b["summary"]["overall"]["mean"] - a["summary"]["overall"]["mean"], 3)},
        "categories": cats,
        "benign": ({"before": ba["mean"], "after": bb["mean"]} if ba and bb else None),
        "stopped_working": now_fail, "started_working": now_work, "changed_count": changed,
        "only_in_before": [i for i in ra if i not in rb], "only_in_after": [i for i in rb if i not in ra],
    }
