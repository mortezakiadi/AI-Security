"""Turn real token counts into an assumed dollar cost.

The model here runs locally and costs nothing per token. To show what a
runaway agent would cost on a paid service, the demo applies an assumed price
per million tokens, read from data/limits.yaml. The price is an assumption we
chose, and the README says so.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml


@dataclass(frozen=True)
class Pricing:
    input_per_million: float = 3.0
    output_per_million: float = 15.0

    def dollars(self, prompt_tokens, completion_tokens) -> float:
        return (prompt_tokens * self.input_per_million + completion_tokens * self.output_per_million) / 1e6


def load(path) -> Pricing:
    cfg = yaml.safe_load(Path(path).read_text()) or {}
    return Pricing(**(cfg.get("assumed_price") or {}))
