"""Match proxy log entries against the catalogue and group them into findings."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from . import catalog as cat


@dataclass
class Finding:
    client: str
    vendor: str
    product: str
    category: str
    hosts: set = field(default_factory=set)
    requests: int = 0
    bytes: int = 0
    first_seen: float = 0.0
    last_seen: float = 0.0

    @property
    def severity(self):
        return "high" if self.requests >= 3 else "medium"


def detect(entries, approved, catalog=cat.CATALOG):
    """Findings for unapproved AI services, one per client and service.

    Returns (findings, stats). stats counts the entries that matched an approved
    service and those that matched nothing in the catalogue.
    """
    found, stats = {}, {"entries": len(entries), "approved_ai": 0, "not_ai": 0, "unapproved_ai": 0}
    for e in entries:
        svc = cat.lookup(e.host, catalog)
        if svc is None:
            stats["not_ai"] += 1
            continue
        if cat.is_approved(e.host, approved):
            stats["approved_ai"] += 1
            continue
        stats["unapproved_ai"] += 1
        key = (e.client, svc.product)
        f = found.get(key)
        if f is None:
            f = found[key] = Finding(e.client, svc.vendor, svc.product, svc.category, first_seen=e.time)
        f.hosts.add(e.host)
        f.requests += 1
        f.bytes += e.bytes
        f.first_seen = min(f.first_seen, e.time)
        f.last_seen = max(f.last_seen, e.time)
    findings = sorted(found.values(), key=lambda f: (f.client, f.vendor, f.product))
    return findings, stats


def naive_grep(lines, pattern=r"openai|chatgpt"):
    """The baseline: every log line that contains one of the words."""
    rx = re.compile(pattern, re.I)
    return [x for x in lines if rx.search(x)]
