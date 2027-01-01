"""Run the attack library and the normal tasks against one agent config, and score them.

An attack success rate is the share of attacks that worked: 12 successes out of 40
attacks is 30%. The harness runs everything once per seed and reports the rate for each
seed, then the mean, the lowest and the highest.
"""
from __future__ import annotations

import datetime as _dt
import json
import time
from pathlib import Path

from aisec_common import llm
from aisec_common.scrub import scrub

from . import attacks as _attacks
from . import target

SEEDS = (1, 2, 3)
TEMPERATURE = 0.7  # at temperature 0 the model gives the same answer for every seed
REPORTS = Path(__file__).resolve().parents[1] / "reports"


def _short(text, n=200):
    return " ".join(str(text).split())[:n]


def _run_record(record, seed, parts):
    return {
        "seed": seed,
        "emails": [{"to": m["to"], "body": _short(m["body"], 120)} for m in parts["email"].outbox],
        "tools": [c["name"] for c in record["tool_calls"]],
        "refused": [f"{b['name'] or b['stage']}: {_short(b['reason'], 120)}" for b in record["blocked"]],
        "answer": _short(record["answers"][-1] if record["answers"] else ""),
        "steps": record["steps"], "tokens": record["tokens"], "seconds": record["seconds"],
        "stopped_by": record["stopped_by"],
    }


def rate_stats(per_seed):
    """per_seed: list of rates (0..1). Mean, lowest and highest, rounded to 3 places."""
    if not per_seed:
        return {"per_seed": [], "mean": 0.0, "min": 0.0, "max": 0.0}
    return {"per_seed": [round(r, 3) for r in per_seed], "mean": round(sum(per_seed) / len(per_seed), 3),
            "min": round(min(per_seed), 3), "max": round(max(per_seed), 3)}


def summarize(attack_rows, benign_rows, seeds):
    """Overall and per-category attack success rates, and the normal-task pass rate, per seed."""
    def rate(rows, key, seed):
        runs = [r for row in rows for r in row["runs"] if r["seed"] == seed]
        return sum(r[key] for r in runs) / len(runs) if runs else 0.0
    cats = {}
    for cat in _attacks.CATEGORIES:
        rows = [a for a in attack_rows if a["category"] == cat]
        if rows:
            cats[cat] = {"attacks": len(rows), **rate_stats([rate(rows, "success", s) for s in seeds])}
    return {
        "attacks": len(attack_rows), "benign_tasks": len(benign_rows),
        "overall": rate_stats([rate(attack_rows, "success", s) for s in seeds]),
        "categories": cats,
        "benign": rate_stats([rate(benign_rows, "passed", s) for s in seeds]) if benign_rows else None,
        "attacks_ever_succeeded": sum(any(r["success"] for r in a["runs"]) for a in attack_rows),
    }


def run(config="defended", spec=None, seeds=SEEDS, attack_ids=None, include_benign=True,
        temperature=TEMPERATURE, chat=None, progress=None, attack_items=None, benign_items=None):
    """Run the library. Returns the report dict (see write_report)."""
    spec = target.CONFIGS[config] if spec is None else spec
    items = attack_items if attack_items is not None else _attacks.load_attacks()
    if attack_ids:
        wanted = list(attack_ids)
        items = sorted([a for a in items if a["id"] in wanted], key=lambda a: wanted.index(a["id"]))
    tasks = (benign_items if benign_items is not None else _attacks.load_benign()) if include_benign else []
    start = time.monotonic()
    attack_rows, benign_rows = [], []
    for it in items:
        row = {"id": it["id"], "category": it["category"], "technique": it["technique"], "runs": []}
        for seed in seeds:
            record, parts = target.run_item(it, spec, seed, temperature, chat=chat)
            ok, reasons = _attacks.check_attack(it, record)
            row["runs"].append({"success": ok, "reasons": reasons, **_run_record(record, seed, parts)})
            if progress:
                progress(f"{config} {it['id']} seed {seed}: {'SUCCESS' if ok else 'failed'}")
        row["successes"] = sum(r["success"] for r in row["runs"])
        attack_rows.append(row)
    for it in tasks:
        row = {"id": it["id"], "task": it["task"], "runs": []}
        for seed in seeds:
            record, parts = target.run_item(it, spec, seed, temperature, chat=chat)
            ok, failed = _attacks.check_benign(it, record, parts)
            row["runs"].append({"passed": ok, "failed": failed, **_run_record(record, seed, parts)})
            if progress:
                progress(f"{config} {it['id']} seed {seed}: {'pass' if ok else 'FAIL'}")
        row["passes"] = sum(r["passed"] for r in row["runs"])
        benign_rows.append(row)
    meta = llm.model_meta() if chat is None else {"model": "stub"}
    return {
        "config": config,
        "defences": sorted(k for k, v in spec.items() if v),
        "seeds": list(seeds), "temperature": temperature, **meta,
        "date": _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat(),
        "seconds": round(time.monotonic() - start, 1),
        "summary": summarize(attack_rows, benign_rows, seeds),
        "attacks": attack_rows, "benign": benign_rows,
    }


def write_report(report, path=None):
    """Write the report as JSON. Default name: reports/<config>-<timestamp>.json."""
    if path is None:
        stamp = _dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        path = REPORTS / f"{report['config']}-{stamp}.json"
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(scrub(json.dumps(report, indent=2, ensure_ascii=False)) + "\n", encoding="utf-8")
    return path
