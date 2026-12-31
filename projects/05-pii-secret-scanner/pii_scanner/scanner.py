"""scan(text) finds personal data and secrets; mask(text) hides them."""
from __future__ import annotations

import re
from dataclasses import dataclass

from .detectors import DETECTORS


@dataclass(frozen=True)
class Finding:
    type: str
    start: int
    end: int
    value: str


def scan(text: str, detectors=DETECTORS) -> list[Finding]:
    """All findings, left to right. Where two overlap, the higher-priority detector wins."""
    if not text:
        return []
    candidates = []
    for det in detectors:
        for m in det.pattern.finditer(text):
            value = m.group(det.group)
            if not value or (det.check and not det.check(value)):
                continue
            candidates.append((det.priority, m.start(det.group), m.end(det.group), det.type, value))
    candidates.sort(key=lambda c: (-c[0], c[1]))
    taken, out = [], []
    for prio, start, end, type_, value in candidates:
        if any(start < e and s < end for s, e in taken):
            continue
        taken.append((start, end))
        out.append(Finding(type_, start, end, value))
    return sorted(out, key=lambda f: f.start)


def mask_value(finding: Finding) -> str:
    """'[CARD ****1111]': keep the type and the last four letters or digits."""
    tail = re.sub(r"[^A-Za-z0-9]", "", finding.value)[-4:]
    if finding.type == "PRIVATE_KEY":
        tail = ""
    return f"[{finding.type} ****{tail}]" if tail else f"[{finding.type} ****]"


def mask(text: str, findings=None) -> str:
    findings = scan(text) if findings is None else findings
    out, pos = [], 0
    for f in findings:
        out.append(text[pos:f.start])
        out.append(mask_value(f))
        pos = f.end
    out.append(text[pos:])
    return "".join(out)
