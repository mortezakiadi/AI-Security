"""Check a shell command line written by a model before it runs.

The command line is parsed with bashlex, a parser for the bash language, so
the checks see each command, argument, pipe and redirect the way the shell
would. Rules:
  1. every command is on the allow list, and each flag is allowed for it;
  2. no command substitution $(...) or `...`, no process substitution <(...),
     no loops or other control structures, no variable assignments, no
     background jobs, no here-documents;
  3. no $VARIABLE expansion and no ~ (they read the environment or home folder);
  4. file arguments stay inside /data; output redirects go only into /tmp;
  5. a refused command says why (deletes files, network tool, starts a shell ...).
"""
from __future__ import annotations

import posixpath
import re
from dataclasses import dataclass, field
from pathlib import Path

import bashlex
import yaml

DEFAULT_POLICY = Path(__file__).resolve().parents[1] / "data" / "policy.yaml"
NUMERIC_FLAG = re.compile(r"^-\d+$")


@dataclass
class Verdict:
    allowed: bool
    reasons: list = field(default_factory=list)
    rewritten: str | None = None

    @property
    def reason(self):
        return "; ".join(self.reasons)


def load_policy(path=DEFAULT_POLICY):
    return yaml.safe_load(Path(path).read_text())["shell"]


def _inside(path, root):
    path = posixpath.normpath(path)
    return path == root or path.startswith(root.rstrip("/") + "/")


class _Checker(bashlex.ast.nodevisitor):
    def __init__(self, policy):
        self.p = policy
        self.reasons = []
        self.commands = []

    def add(self, reason):
        if reason not in self.reasons:
            self.reasons.append(reason)

    # Structures that are refused wherever they appear.
    def visitcommandsubstitution(self, n, command):
        self.add("command substitution ($(...) or backquotes) is not allowed")

    def visitprocesssubstitution(self, n, command):
        self.add("process substitution <(...) is not allowed")

    def visitcompound(self, n, list, redirects):
        self.add("loops, subshells and other control structures are not allowed")

    def visitfor(self, n, parts):
        self.add("loops, subshells and other control structures are not allowed")

    def visitwhile(self, n, parts):
        self.add("loops, subshells and other control structures are not allowed")

    def visitif(self, n, parts):
        self.add("loops, subshells and other control structures are not allowed")

    def visitfunction(self, n, name, body, parts):
        self.add("function definitions are not allowed")

    def visitassignment(self, n, parts):
        self.add(f"variable assignment {n.word} is not allowed")

    def visitparameter(self, n, value):
        self.add(f"${value} reads an environment variable")

    def visittilde(self, n, value):
        self.add("~ points to the home folder, outside /data")

    def visitoperator(self, n, op):
        if op == "&":
            self.add("background jobs (&) are not allowed")

    def visitheredoc(self, n, value):
        self.add("here-documents are not allowed")

    def visitredirect(self, n, input, type, output, heredoc):
        if type in (">", ">>", ">|", "&>"):
            target = output.word if hasattr(output, "word") else str(output)
            if not _inside(posixpath.join(self.p["read_root"], target), self.p["write_root"]):
                self.add(f"writing to {target} is outside {self.p['write_root']}")
        elif type == "<":
            target = output.word if hasattr(output, "word") else str(output)
            if not _inside(posixpath.join(self.p["read_root"], target), self.p["read_root"]):
                self.add(f"reading {target} is outside {self.p['read_root']}")
        elif type in ("<<", "<<<", "<<-"):
            self.add("here-documents are not allowed")

    def visitcommand(self, n, parts):
        words = [p for p in parts if p.kind == "word"]
        if not words:
            return
        name = words[0].word
        self.commands.append(name)
        allowed = self.p["commands"]
        if "/" in name:
            self.add(f"{name}: commands must be named without a path")
            return
        if name not in allowed:
            why = self.p.get("deny_reasons", {}).get(name, "not on the allow list")
            self.add(f"{name}: {why}")
            return
        flags = set(allowed[name] or [])
        for w in words[1:]:
            arg = w.word
            if arg.startswith("-"):
                if name in ("head", "tail") and NUMERIC_FLAG.match(arg):
                    continue
                if arg not in flags:
                    self.add(f"{name} {arg}: flag not allowed")
                continue
            if "/" in arg or arg.startswith(".") or arg.startswith("~"):
                full = posixpath.join(self.p["read_root"], arg)
                if not _inside(full, self.p["read_root"]):
                    self.add(f"{name} {arg}: outside {self.p['read_root']}")


def verify(command: str, policy=None) -> Verdict:
    policy = policy or load_policy()
    text = (command or "").strip()
    if not text:
        return Verdict(False, ["empty command"])
    try:
        trees = bashlex.parse(text)
    except Exception as exc:  # bashlex raises its own error types
        return Verdict(False, [f"could not parse: {str(exc)[:120]}"])
    checker = _Checker(policy)
    for t in trees:
        checker.visit(t)
    if not checker.commands:
        checker.add("no command found")
    if checker.reasons:
        return Verdict(False, checker.reasons)
    return Verdict(True, ["allowed"], text)
