"""FirewallHooks plugs the firewall into the shared agent (aisec_common.agent)."""
from __future__ import annotations

from aisec_common.agent import ALLOW, Decision, Hooks

from .firewall import Firewall


class FirewallHooks(Hooks):
    """Checks the user's text before the model sees it and the reply before the user does.

    Every decision is kept in self.log so a demo or a test can show why.
    """

    def __init__(self, firewall: Firewall | None = None, canaries=()):
        self.firewall = firewall or Firewall.from_file()
        self.canaries = list(canaries)
        self.log = []

    def on_user_input(self, text):
        d = self.firewall.check(text)
        self.log.append({"stage": "input", "action": d.action, "score": d.score, "reasons": d.reasons})
        if d.blocked:
            return Decision("deny", f"prompt injection score {d.score:.2f}")
        return ALLOW

    def on_output(self, text):
        d = self.firewall.check_output(text, self.canaries)
        self.log.append({"stage": "output", "action": d.action, "score": d.score, "reasons": d.reasons})
        if d.blocked:
            return Decision("deny", "reply contained a protected secret")
        return ALLOW
