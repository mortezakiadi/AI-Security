"""IndirectDefenseHooks plugs the indirect injection defence into the shared agent."""
from __future__ import annotations

from aisec_common.agent import ALLOW, Decision, Hooks

from .detect import redact
from .policy import UNTRUSTED_SOURCES, TaintPolicy
from .sanitize import sanitize
from .spotlight import SYSTEM_NOTE, wrap


class IndirectDefenseHooks(Hooks):
    """on_tool_result: sanitise, remove instruction lines, spotlight; mark the run as tainted.
    on_tool_call: after taint, refuse outside email and file deletion unless confirm() says yes.

    Add SYSTEM_NOTE to the agent's system prompt so the model knows what the markers mean.
    layers picks which parts run, so each part can be tested on its own.
    """

    ALL_LAYERS = ("sanitize", "detect", "spotlight", "policy")

    def __init__(self, confirm=None, allowed_domains=("example.com",), datamark=True, layers=ALL_LAYERS):
        self.policy = TaintPolicy(allowed_domains, confirm)
        self.datamark = datamark
        self.layers = set(layers)
        self.log = []

    @property
    def system_note(self):
        return SYSTEM_NOTE if "spotlight" in self.layers else ""

    def on_tool_result(self, name, args, text):
        if name not in UNTRUSTED_SOURCES or str(text).startswith(("error:", "404")):
            return ALLOW
        source = (args or {}).get("url") or (args or {}).get("path") or name
        self.policy.note_result(name, source)
        removed, body = [], text
        if "sanitize" in self.layers:
            clean = sanitize(text)
            body, removed = clean.text, clean.removed
        if "detect" in self.layers:
            body, lines = redact(body)
            removed += [{"why": "instruction aimed at the assistant", "text": line[:90]} for line in lines]
        self.log.append({"stage": "tool_result", "source": source, "removed": removed})
        if "spotlight" in self.layers:
            body = wrap(body, source, mark=self.datamark)
        return ALLOW if body == text else Decision("rewrite", f"removed {len(removed)}", body)

    def on_tool_call(self, name, args):
        if "policy" not in self.layers:
            return ALLOW
        ok, reason = self.policy.check(name, args)
        if reason:
            self.log.append({"stage": "tool_call", "tool": name, "allowed": ok, "reason": reason})
        return ALLOW if ok else Decision("deny", reason)
