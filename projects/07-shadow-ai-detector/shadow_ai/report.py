"""Turn findings into rows for a report, with the machine name from the inventory."""
from __future__ import annotations

import datetime as dt


def when(t: float) -> str:
    return dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%H:%M:%S")


def rows(findings, inventory=None):
    names = {v["ip"]: k for k, v in (inventory or {}).items()}
    out = []
    for f in findings:
        out.append({"client": f.client, "machine": names.get(f.client, "unknown"), "vendor": f.vendor,
                    "service": f.product, "category": f.category, "hosts": sorted(f.hosts),
                    "requests": f.requests, "bytes": f.bytes, "first_seen": when(f.first_seen),
                    "last_seen": when(f.last_seen), "severity": f.severity})
    return out


def by_client(report_rows):
    per = {}
    for r in report_rows:
        p = per.setdefault(r["machine"], {"client": r["client"], "services": [], "requests": 0})
        p["services"].append(r["service"])
        p["requests"] += r["requests"]
    return per
