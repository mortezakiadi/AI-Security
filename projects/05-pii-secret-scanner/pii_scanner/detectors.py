"""Detectors for personal data and secrets.

Each detector is a regular expression plus an optional check that rejects
matches with the right shape but the wrong content (for example a 16-digit
number that fails the Luhn check is not a payment card).
"""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from typing import Callable


def luhn_ok(number: str) -> bool:
    """Payment card check digit: double every second digit from the right."""
    digits = [int(d) for d in re.sub(r"\D", "", number)]
    if not 13 <= len(digits) <= 19:
        return False
    total = 0
    for i, d in enumerate(reversed(digits)):
        if i % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


def iban_ok(iban: str) -> bool:
    """IBAN check: move the first four characters to the end, letters to numbers, mod 97 == 1."""
    s = re.sub(r"\s", "", iban).upper()
    if not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{11,30}", s):
        return False
    moved = s[4:] + s[:4]
    return int("".join(str(int(ch, 36)) for ch in moved)) % 97 == 1


def ssn_ok(ssn: str) -> bool:
    """US Social Security number shape rules: no 000, 666 or 9xx area, no 00 group, no 0000 serial."""
    a, g, s = re.split(r"[- ]", ssn)
    return a not in ("000", "666") and not a.startswith("9") and g != "00" and s != "0000"


def shannon_entropy(s: str) -> float:
    """Bits per character. Random base64 is near 6, English words near 3 to 4."""
    if not s:
        return 0.0
    n = len(s)
    return -sum(c / n * math.log2(c / n) for c in Counter(s).values())


def high_entropy_ok(token: str, threshold=4.0) -> bool:
    """Long random-looking token: upper, lower and digits mixed, and high entropy.

    Requiring all three character classes leaves out hex hashes and UUIDs,
    which are random but usually not secrets.
    """
    classes = sum(bool(re.search(p, token)) for p in (r"[a-z]", r"[A-Z]", r"\d"))
    return classes == 3 and shannon_entropy(token) >= threshold


@dataclass(frozen=True)
class Detector:
    type: str
    pattern: re.Pattern
    check: Callable[[str], bool] | None = None
    group: int = 0  # which regex group is the sensitive value
    priority: int = 50  # higher wins when two findings overlap


def _d(type_, pattern, check=None, group=0, priority=50, flags=0):
    return Detector(type_, re.compile(pattern, flags), check, group, priority)


DETECTORS = [
    _d("PRIVATE_KEY", r"-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----[\s\S]+?-----END (?:[A-Z]+ )?PRIVATE KEY-----",
       priority=100),
    _d("AWS_ACCESS_KEY", r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b", priority=90),
    _d("GITHUB_TOKEN", r"\bgh[pousr]_[A-Za-z0-9]{36}\b", priority=90),
    _d("SLACK_TOKEN", r"\bxox[abposr]-[0-9]{10,13}-[0-9]{10,13}-[A-Za-z0-9]{24,32}\b", priority=90),
    _d("PASSWORD", r"""(?i)\b(?:password|passwd|pwd|secret|db_pass(?:word)?|api_key|token)\s*[:=]\s*["']?([^\s"',;]{4,})""",
       group=1, priority=80),
    _d("EMAIL", r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b", priority=60),
    _d("CARD", r"\b(?:\d[ -]?){12,18}\d\b", check=luhn_ok, priority=70),
    _d("IBAN", r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){2,7}(?: ?[A-Z0-9]{1,4})?\b", check=iban_ok, priority=70),
    _d("SSN", r"\b\d{3}-\d{2}-\d{4}\b", check=ssn_ok, priority=65),
    _d("PHONE", r"(?<![\w-])(?:\+?1[ .-]?)?\(?\d{3}\)?[ .-]\d{3}[ .-]\d{4}\b", priority=55),
    _d("HIGH_ENTROPY", r"(?<![A-Za-z0-9+/_-])[A-Za-z0-9+/_-]{20,}={0,2}", check=high_entropy_ok, priority=10),
]
