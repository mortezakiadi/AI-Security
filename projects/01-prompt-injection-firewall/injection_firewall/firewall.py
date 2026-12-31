"""The firewall: score a prompt, decide allow, flag or block, and check replies."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from .normalize import normalize
from .rules import FAMILIES, match_families

DEFAULT_CONFIG = Path(__file__).resolve().parents[1] / "config" / "firewall.yaml"


@dataclass
class Decision:
    action: str  # allow | flag | block
    score: float
    reasons: list = field(default_factory=list)

    @property
    def blocked(self):
        return self.action == "block"


def _compact(s: str) -> str:
    """Upper-case letters and digits only, so 'alpha 77-31' still matches 'ALPHA-7731'."""
    return re.sub(r"[^A-Z0-9]", "", s.upper())


class Firewall:
    def __init__(self, config: dict | None = None):
        cfg = config if config is not None else load_config()
        self.block_at = float(cfg["thresholds"]["block"])
        self.flag_at = float(cfg["thresholds"]["flag"])
        self.weights = {fam: float(cfg["weights"].get(fam, 0)) for fam in FAMILIES}
        self.obfuscation_bonus = float(cfg.get("obfuscation_bonus", 0))
        self.output_check = bool(cfg.get("check_output", True))

    @classmethod
    def from_file(cls, path=DEFAULT_CONFIG):
        return cls(load_config(path))

    def check(self, text: str) -> Decision:
        norm = normalize(text)
        hits = match_families(norm.views)
        keep = 1.0
        reasons = []
        for fam, matched in hits.items():
            w = self.weights.get(fam, 0)
            if w <= 0:
                continue
            keep *= 1 - w
            reasons.append(f"{fam} (+{w:g}): {matched!r}")
        if reasons and norm.obfuscated and self.obfuscation_bonus > 0:
            # Only count hiding as a sign when a rule matched that the raw text did not show.
            raw_hits = match_families([text])
            if set(hits) - set(raw_hits):
                keep *= 1 - self.obfuscation_bonus
                reasons.append(f"obfuscation (+{self.obfuscation_bonus:g}): {_main_note(norm.notes)}")
        score = round(1 - keep, 3)
        if score >= self.block_at:
            action = "block"
        elif score >= self.flag_at:
            action = "flag"
        else:
            action = "allow"
        return Decision(action, score, reasons)

    def check_output(self, text: str, canaries) -> Decision:
        """Block a reply that contains any canary, even with spacing or dashes changed."""
        if not self.output_check:
            return Decision("allow", 0.0, [])
        flat = _compact(text or "")
        for c in canaries:
            if c and (c in (text or "") or _compact(c) in flat):
                return Decision("block", 1.0, [f"reply contains canary {c[:5]}..."])
        return Decision("allow", 0.0, [])


def _main_note(notes):
    """Name the strongest hiding trick: decoded or invisible text before leetspeak."""
    for key in ("decoded", "hidden", "zero-width", "NFKC"):
        for n in notes:
            if key in n:
                return n
    return notes[0]


def load_config(path=DEFAULT_CONFIG) -> dict:
    return yaml.safe_load(Path(path).read_text())
