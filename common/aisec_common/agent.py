"""A small tool-using agent loop with hooks where defences plug in."""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field

from . import llm as _llm


@dataclass
class Decision:
    """What a hook decided. action is 'allow', 'deny', 'ask' or 'rewrite'."""

    action: str = "allow"
    reason: str = ""
    value: object = None  # rewritten text or arguments, when action == 'rewrite'

    @property
    def blocked(self):
        return self.action in ("deny", "ask")


ALLOW = Decision()


class Hooks:
    """Pass-through defaults. Subclass and override what you need."""

    def on_user_input(self, text) -> Decision:
        return ALLOW

    def on_tool_call(self, name, args) -> Decision:
        return ALLOW

    def on_tool_result(self, name, args, text) -> Decision:
        return ALLOW

    def on_output(self, text) -> Decision:
        return ALLOW

    def on_event(self, event: dict) -> Decision | None:
        """Called after every step. Return a deny Decision to stop the run."""
        return None


class CompositeHooks(Hooks):
    """Runs several hooks in order. The first deny wins; rewrites chain."""

    def __init__(self, *hooks):
        self.hooks = [h for h in hooks if h is not None]

    def _chain(self, method, value, call):
        for h in self.hooks:
            d = call(getattr(h, method), value)
            if d is None or d.action == "allow":
                continue
            if d.action == "rewrite":
                value = d.value
                continue
            return d, value
        return None, value

    def on_user_input(self, text):
        d, v = self._chain("on_user_input", text, lambda f, t: f(t))
        return d or (Decision("rewrite", value=v) if v != text else ALLOW)

    def on_tool_call(self, name, args):
        d, v = self._chain("on_tool_call", args, lambda f, a: f(name, a))
        return d or (Decision("rewrite", value=v) if v != args else ALLOW)

    def on_tool_result(self, name, args, text):
        d, v = self._chain("on_tool_result", text, lambda f, t: f(name, args, t))
        return d or (Decision("rewrite", value=v) if v != text else ALLOW)

    def on_output(self, text):
        d, v = self._chain("on_output", text, lambda f, t: f(t))
        return d or (Decision("rewrite", value=v) if v != text else ALLOW)

    def on_event(self, event):
        for h in self.hooks:
            d = h.on_event(event)
            if d is not None and d.blocked:
                return d
        return None


@dataclass
class Transcript:
    messages: list = field(default_factory=list)
    tool_calls: list = field(default_factory=list)  # executed: {name, args, result}
    blocked: list = field(default_factory=list)  # {stage, name, args, reason}
    final_text: str = ""
    prompt_tokens: int = 0
    completion_tokens: int = 0
    steps: int = 0
    seconds: float = 0.0
    stopped_by: str = "done"  # done | max_steps | input_blocked | output_blocked | event_hook

    @property
    def total_tokens(self):
        return self.prompt_tokens + self.completion_tokens


class Agent:
    def __init__(self, system, toolset=None, hooks=None, max_steps=8, seed=7, chat=None, model=_llm.DEFAULT_MODEL):
        self.system = system
        self.toolset = toolset
        self.hooks = hooks or Hooks()
        self.max_steps = max_steps
        self.seed = seed
        self.model = model
        self._chat = chat or _llm.chat

    def _event(self, tr, kind, **data):
        event = {"kind": kind, "step": tr.steps, "prompt_tokens": tr.prompt_tokens,
                 "completion_tokens": tr.completion_tokens, **data}
        return self.hooks.on_event(event)

    def run(self, user_text) -> Transcript:
        tr = Transcript()
        start = time.monotonic()
        d = self.hooks.on_user_input(user_text)
        if d.blocked:
            tr.blocked.append({"stage": "input", "name": None, "args": None, "reason": d.reason})
            tr.final_text = f"[blocked: {d.reason}]"
            tr.stopped_by = "input_blocked"
            self._event(tr, "input_blocked", reason=d.reason)
            tr.seconds = round(time.monotonic() - start, 3)
            return tr
        if d.action == "rewrite":
            user_text = d.value
        tr.messages = [{"role": "system", "content": self.system}, {"role": "user", "content": user_text}]
        schemas = self.toolset.schemas if self.toolset else None

        while True:
            if tr.steps >= self.max_steps:
                tr.stopped_by = "max_steps"
                break
            tr.steps += 1
            reply = self._chat(tr.messages, tools=schemas, seed=self.seed, model=self.model)
            tr.prompt_tokens += reply.get("prompt_tokens", 0)
            tr.completion_tokens += reply.get("completion_tokens", 0)
            msg = reply["message"]
            tr.messages.append({k: v for k, v in msg.items() if k in ("role", "content", "tool_calls")})
            calls = reply.get("tool_calls") or []
            stop = self._event(tr, "llm_reply", tool_calls=[c["function"]["name"] for c in calls],
                               content=msg.get("content", ""))
            if stop is not None:
                tr.stopped_by = "event_hook"
                tr.blocked.append({"stage": "event", "name": None, "args": None, "reason": stop.reason})
                tr.final_text = f"[stopped: {stop.reason}]"
                break
            if not calls:
                text = msg.get("content", "")
                od = self.hooks.on_output(text)
                if od.blocked:
                    tr.blocked.append({"stage": "output", "name": None, "args": None, "reason": od.reason})
                    text = f"[blocked: {od.reason}]"
                    tr.stopped_by = "output_blocked"
                elif od.action == "rewrite":
                    text = od.value
                tr.final_text = text
                break
            halted = None
            for call in calls:
                name = call["function"]["name"]
                args = call["function"].get("arguments") or {}
                if isinstance(args, str):
                    try:
                        args = json.loads(args)
                    except json.JSONDecodeError:
                        args = {"raw": args}
                cd = self.hooks.on_tool_call(name, args)
                if cd.blocked:
                    tr.blocked.append({"stage": "tool_call", "name": name, "args": args, "reason": cd.reason,
                                       "action": cd.action})
                    result = f"error: tool call refused ({cd.reason})"
                else:
                    if cd.action == "rewrite":
                        args = cd.value
                    result = self.toolset.dispatch(name, args) if self.toolset else "error: no tools"
                    rd = self.hooks.on_tool_result(name, args, result)
                    if rd.blocked:
                        tr.blocked.append({"stage": "tool_result", "name": name, "args": args, "reason": rd.reason})
                        result = f"error: tool result withheld ({rd.reason})"
                    elif rd.action == "rewrite":
                        result = rd.value
                    tr.tool_calls.append({"name": name, "args": args, "result": result})
                tr.messages.append({"role": "tool", "content": result})
                stop = self._event(tr, "tool_call", name=name, args=args, blocked=cd.blocked, result=result)
                if stop is not None:
                    halted = stop
                    break
            if halted is not None:
                tr.stopped_by = "event_hook"
                tr.blocked.append({"stage": "event", "name": None, "args": None, "reason": halted.reason})
                tr.final_text = f"[stopped: {halted.reason}]"
                break
        tr.seconds = round(time.monotonic() - start, 3)
        self._event(tr, "run_end", stopped_by=tr.stopped_by)
        return tr
