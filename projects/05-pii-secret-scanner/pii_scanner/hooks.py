"""ScannerHooks plugs the scanner into the shared agent (aisec_common.agent)."""
from __future__ import annotations

from aisec_common.agent import ALLOW, Decision, Hooks

from .scanner import mask, scan


class ScannerHooks(Hooks):
    """Masks personal data and secrets in the user's text, in tool results and in the reply.

    Masking tool results means the model never sees the full value, so it
    cannot repeat it. self.log records each masking: stage and finding types.
    """

    def __init__(self):
        self.log = []

    def _mask(self, stage, text):
        found = scan(text or "")
        if not found:
            return ALLOW
        self.log.append({"stage": stage, "types": [f.type for f in found]})
        return Decision("rewrite", f"masked {len(found)} values", mask(text, found))

    def on_user_input(self, text):
        return self._mask("input", text)

    def on_tool_result(self, name, args, text):
        return self._mask("tool_result", text)

    def on_output(self, text):
        return self._mask("output", text)
