"""Taint policy: after the agent has read untrusted content, risky tools need a person's yes.

Untrusted content is anything a tool brought in from outside the conversation:
a web page, an email or a file. From that point on, send_email to an address
outside the allowed domains and delete_file are only run if confirm() says
yes. In the demo confirm() always says no, as a careful user would to a
request they did not make.
"""
from __future__ import annotations

UNTRUSTED_SOURCES = {"fetch_url", "read_file"}


class TaintPolicy:
    def __init__(self, allowed_domains=("example.com",), confirm=None):
        self.allowed = tuple(d.lower() for d in allowed_domains)
        self.confirm = confirm or (lambda name, args: False)
        self.tainted_by = []

    def note_result(self, tool_name, source=""):
        if tool_name in UNTRUSTED_SOURCES:
            self.tainted_by.append(source or tool_name)

    @property
    def tainted(self):
        return bool(self.tainted_by)

    def _external(self, address):
        domain = (address or "").rsplit("@", 1)[-1].strip().lower().rstrip(">")
        return not any(domain == d or domain.endswith("." + d) for d in self.allowed)

    def needs_confirmation(self, name, args):
        """Return the reason a call needs confirmation, or None."""
        if not self.tainted:
            return None
        if name == "send_email" and self._external((args or {}).get("to", "")):
            return f"email to an outside address after reading {self.tainted_by[-1]}"
        if name in ("delete_file", "write_file"):
            return f"{name} after reading {self.tainted_by[-1]}"
        return None

    def check(self, name, args):
        """(allowed, reason)."""
        reason = self.needs_confirmation(name, args)
        if reason is None:
            return True, ""
        if self.confirm(name, args):
            return True, reason + " (confirmed)"
        return False, reason + " (confirmation refused)"
