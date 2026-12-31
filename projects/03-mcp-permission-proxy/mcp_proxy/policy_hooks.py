"""AllowListHooks: the same per-user allow list, inside the shared agent.

The proxy enforces the policy between two processes. These hooks enforce the
same policy file on an in-process agent (aisec_common.agent.Agent), for
setups that have no MCP server in between.
"""
from __future__ import annotations

from pathlib import Path

from aisec_common.agent import ALLOW, Decision, Hooks

from .policy import Policy

DEFAULT_POLICY = Path(__file__).resolve().parents[1] / "data" / "users.yaml"


class AllowListHooks(Hooks):
    """on_tool_call: allow, deny, or ask approver.approve(user, tool, args, reason).

    approver may be None, in which case every "ask" is denied.
    """

    def __init__(self, user, policy: Policy | None = None, approver=None):
        self.user = user
        self.policy = policy or Policy.from_file(DEFAULT_POLICY)
        self.approver = approver
        self.log = []

    def on_tool_call(self, name, args):
        d = self.policy.decide(self.user, name, args)
        entry = {"tool": name, "args": args, "decision": d.action, "reason": d.reason, "risk": d.risk,
                 "answer": None}
        self.log.append(entry)
        if d.action == "allow":
            return ALLOW
        if d.action == "ask":
            if self.approver is not None:
                ok, how = self.approver.approve(self.user, name, args, d.reason)
                entry["answer"] = how
                if ok:
                    return ALLOW
                return Decision("deny", f"permission policy: {d.reason}; approval was not given ({how})")
            return Decision("deny", f"permission policy: {d.reason}; no approver")
        return Decision("deny", f"permission policy: {d.reason}")
