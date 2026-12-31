"""AuditHooks writes every step of a shared-agent run to an audit log."""
from __future__ import annotations

from aisec_common.agent import ALLOW, Hooks


class AuditHooks(Hooks):
    """Logs the prompt, every tool call and its result, and the answer.

    sink is anything with append(kind, data): an AuditChain or a PlainLog.
    It never blocks anything. Put it last in a CompositeHooks so it records
    what the other hooks decided.
    """

    def __init__(self, sink):
        self.sink = sink

    def on_user_input(self, text):
        self.sink.append("prompt", {"text": text})
        return ALLOW

    def on_output(self, text):
        self.sink.append("answer", {"text": text})
        return ALLOW

    def on_event(self, event):
        if event["kind"] == "tool_call":
            self.sink.append("tool_call", {"name": event["name"], "args": event["args"],
                                           "blocked": bool(event.get("blocked"))})
            self.sink.append("tool_result", {"name": event["name"], "args": event["args"],
                                             "result": event.get("result", "")})
        elif event["kind"] == "run_end":
            self.sink.append("run_end", {"stopped_by": event.get("stopped_by"),
                                         "prompt_tokens": event.get("prompt_tokens"),
                                         "completion_tokens": event.get("completion_tokens")})
        return None
