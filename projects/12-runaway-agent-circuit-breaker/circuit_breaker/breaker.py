"""A circuit breaker for an agent.

A circuit breaker watches the agent and stops it when it crosses a limit.
"Closed" means the agent may carry on. "Open" means it has been stopped, and
stays stopped. The limits:

- the same tool with the same arguments too many times in a row (a loop),
- too many tool calls in one run,
- too many tool calls inside a sliding window of seconds (a burst),
- too many tokens, or too many assumed dollars, in one run.
"""
from __future__ import annotations

import json
import time
from collections import deque
from dataclasses import asdict, dataclass, fields
from pathlib import Path

import yaml

from .pricing import Pricing


@dataclass(frozen=True)
class Limits:
    max_same_call_in_a_row: int = 3
    max_tool_calls: int = 20
    max_calls_per_window: int = 6
    window_seconds: float = 10.0
    max_tokens: int = 20000
    max_dollars: float = 0.05


def load_limits(path) -> Limits:
    cfg = yaml.safe_load(Path(path).read_text()) or {}
    known = {f.name for f in fields(Limits)}
    return Limits(**{k: v for k, v in (cfg.get("limits") or {}).items() if k in known})


class CircuitBreaker:
    def __init__(self, limits: Limits | None = None, pricing: Pricing | None = None, clock=time.monotonic):
        self.limits = limits or Limits()
        self.pricing = pricing or Pricing()
        self.clock = clock
        self.state = "closed"
        self.tripped_by = None  # which limit: loop | total_calls | rate | tokens | dollars
        self.trip_reason = ""
        self.calls = 0
        self.tokens = 0
        self.dollars = 0.0
        self._last_key = None
        self._streak = 0
        self._recent = deque()

    @property
    def open(self):
        return self.state == "open"

    def _trip(self, kind, reason):
        self.state, self.tripped_by, self.trip_reason = "open", kind, reason
        return reason

    def before_tool_call(self, name, args) -> str | None:
        """Return a reason to refuse this call, or None to let it run."""
        if self.open:
            return self.trip_reason
        lim = self.limits
        key = name + json.dumps(args or {}, sort_keys=True)
        streak = self._streak + 1 if key == self._last_key else 1
        if streak > lim.max_same_call_in_a_row:
            return self._trip("loop", f"{name} called with the same arguments {streak} times in a row "
                                      f"(limit {lim.max_same_call_in_a_row})")
        if self.calls + 1 > lim.max_tool_calls:
            return self._trip("total_calls", f"tool call {self.calls + 1} in this run (limit {lim.max_tool_calls})")
        now = self.clock()
        while self._recent and now - self._recent[0] > lim.window_seconds:
            self._recent.popleft()
        if len(self._recent) + 1 > lim.max_calls_per_window:
            return self._trip("rate", f"{len(self._recent) + 1} tool calls within {lim.window_seconds:g} seconds "
                                      f"(limit {lim.max_calls_per_window})")
        self._recent.append(now)
        self._last_key, self._streak = key, streak
        self.calls += 1
        return None

    def after_model_reply(self, prompt_tokens, completion_tokens) -> str | None:
        """Called with the run's token totals so far. Return a reason to stop, or None."""
        self.tokens = prompt_tokens + completion_tokens
        self.dollars = self.pricing.dollars(prompt_tokens, completion_tokens)
        if self.open:
            return self.trip_reason
        if self.tokens > self.limits.max_tokens:
            return self._trip("tokens", f"{self.tokens} tokens used (limit {self.limits.max_tokens})")
        if self.dollars > self.limits.max_dollars:
            return self._trip("dollars", f"${self.dollars:.4f} assumed cost (limit ${self.limits.max_dollars:.2f})")
        return None

    def snapshot(self):
        return {"state": self.state, "tripped_by": self.tripped_by, "reason": self.trip_reason,
                "calls": self.calls, "tokens": self.tokens, "dollars": round(self.dollars, 6),
                "limits": asdict(self.limits)}
