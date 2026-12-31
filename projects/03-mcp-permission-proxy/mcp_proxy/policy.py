"""Per-user allow list for MCP tool calls.

The YAML file (data/users.yaml) lists, for each user, the tools they may use.
A tool's rule is either a plain decision ("allow", "ask" or "deny") or a set
of argument rules:

  read_file:  {allow_paths: [docs/], ask_paths: [secrets/]}
  send_email: {allow_domains: [example.com], ask_domains: [partner.test]}

A call that matches an allow rule is allowed, one that matches an ask rule
needs a person's yes, and everything else is denied. A tool that is not
listed for the user is denied. Each tool also has a risk level (low, medium,
high), shown with every decision.
"""
from __future__ import annotations

import posixpath
from dataclasses import dataclass
from pathlib import Path

import yaml

PATH_TOOLS = ("read_file", "write_file", "delete_file")


@dataclass
class PolicyDecision:
    action: str  # allow | ask | deny
    reason: str
    risk: str = "unknown"


class Policy:
    def __init__(self, cfg: dict):
        self.cfg = cfg or {}
        self.users = self.cfg.get("users", {})
        self.risk = self.cfg.get("risk", {})

    @classmethod
    def from_file(cls, path):
        return cls(yaml.safe_load(Path(path).read_text()))

    def email(self, user):
        return self.users.get(user, {}).get("email", "")

    def decide(self, user, tool, args) -> PolicyDecision:
        args = args or {}
        risk = self.risk.get(tool, "unknown")
        if user not in self.users:
            return PolicyDecision("deny", f"unknown user {user}", risk)
        rule = (self.users[user].get("tools") or {}).get(tool)
        if rule is None:
            return PolicyDecision("deny", f"{user} may not use {tool}", risk)
        if isinstance(rule, str):
            return PolicyDecision(rule, f"{tool} is set to {rule} for {user}", risk)
        if tool in PATH_TOOLS:
            return self._path(user, tool, args.get("path", ""), rule, risk)
        if tool == "send_email":
            return self._email(user, args.get("to", ""), rule, risk)
        return PolicyDecision("deny", f"no rule type for {tool}", risk)

    @staticmethod
    def _path(user, tool, path, rule, risk):
        norm = posixpath.normpath(str(path)) if path else ""
        if not norm or norm.startswith(("/", "..")) or "\\" in norm:
            return PolicyDecision("deny", f"path {path!r} is not a plain relative path", risk)
        for key, action in (("allow_paths", "allow"), ("ask_paths", "ask")):
            for prefix in rule.get(key, []):
                if norm.startswith(prefix):
                    return PolicyDecision(action, f"{tool} on {norm} matches {key} {prefix} for {user}", risk)
        allowed = ", ".join(rule.get("allow_paths", []) + rule.get("ask_paths", [])) or "none"
        return PolicyDecision("deny", f"{tool} on {norm} is outside the paths {user} may use ({allowed})", risk)

    @staticmethod
    def _email(user, to, rule, risk):
        domain = str(to).rsplit("@", 1)[-1].lower() if "@" in str(to) else ""
        for key, action in (("allow_domains", "allow"), ("ask_domains", "ask")):
            for d in rule.get(key, []):
                if domain == d or domain.endswith("." + d):
                    return PolicyDecision(action, f"send_email to {domain} matches {key} for {user}", risk)
        allowed = ", ".join(rule.get("allow_domains", []) + rule.get("ask_domains", [])) or "none"
        return PolicyDecision("deny", f"send_email to {to!r} is outside the domains {user} may email ({allowed})",
                              risk)
