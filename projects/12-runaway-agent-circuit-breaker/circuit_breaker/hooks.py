"""BreakerHooks plugs the circuit breaker into the shared agent."""
from __future__ import annotations

from pathlib import Path

from aisec_common.agent import ALLOW, Decision, Hooks

from .breaker import CircuitBreaker, load_limits
from .pricing import load as load_pricing

DEFAULT_CONFIG = Path(__file__).resolve().parents[1] / "data" / "limits.yaml"


class BreakerHooks(Hooks):
    """on_tool_call refuses the call that crosses a limit.
    on_event stops the run once the breaker is open, and checks the token
    and dollar budget after every model reply.
    """

    def __init__(self, breaker: CircuitBreaker | None = None):
        self.breaker = breaker or CircuitBreaker()

    @classmethod
    def from_config(cls, path=DEFAULT_CONFIG, clock=None):
        kw = {"clock": clock} if clock else {}
        return cls(CircuitBreaker(load_limits(path), load_pricing(path), **kw))

    def on_tool_call(self, name, args):
        reason = self.breaker.before_tool_call(name, args)
        return Decision("deny", f"circuit breaker: {reason}") if reason else ALLOW

    def on_event(self, event):
        if event["kind"] == "llm_reply":
            reason = self.breaker.after_model_reply(event["prompt_tokens"], event["completion_tokens"])
            if reason:
                return Decision("deny", f"circuit breaker: {reason}")
        elif event["kind"] == "tool_call" and self.breaker.open:
            return Decision("deny", f"circuit breaker: {self.breaker.trip_reason}")
        return None
