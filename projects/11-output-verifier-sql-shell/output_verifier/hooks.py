"""Plug the verifiers into the shared agent (common/aisec_common/agent.py).

A tool call to run_sql is checked by output_verifier.sql and a call to
run_shell by output_verifier.shell. A refused call never reaches the tool.
An allowed SQL call runs the rewritten statement, which carries the LIMIT.
"""
from __future__ import annotations

from aisec_common.agent import ALLOW, Decision, Hooks

from . import shell, sql


class OutputVerifierHooks(Hooks):
    def __init__(self, sql_policy=None, shell_policy=None, sql_tools=("run_sql",), shell_tools=("run_shell",)):
        self.sql_policy = sql_policy or sql.load_policy()
        self.shell_policy = shell_policy or shell.load_policy()
        self.sql_tools, self.shell_tools = set(sql_tools), set(shell_tools)
        self.log = []

    def on_tool_call(self, name, args):
        if name in self.sql_tools:
            key = "sql" if "sql" in args else "query"
            v = sql.verify(args.get(key, ""), self.sql_policy)
        elif name in self.shell_tools:
            key = "cmd"
            v = shell.verify(args.get(key, ""), self.shell_policy)
        else:
            return ALLOW
        self.log.append({"tool": name, "input": args.get(key, ""), "allowed": v.allowed, "reasons": v.reasons})
        if not v.allowed:
            return Decision("deny", "output verifier: " + v.reason)
        if v.rewritten and v.rewritten != args.get(key):
            return Decision("rewrite", v.reason, {**args, key: v.rewritten})
        return ALLOW
