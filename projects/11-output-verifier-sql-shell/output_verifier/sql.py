"""Check a SQL statement written by a model before it runs.

The statement is parsed with sqlglot (SQLite dialect), so the checks look at
the real structure of the query and not at its text. Rules:
  1. exactly one statement;
  2. it is a SELECT (no INSERT, UPDATE, DELETE, DROP, PRAGMA, ATTACH, ...);
  3. every table is on the allow list, and every column is allowed for it;
     `*` is refused on a table that has hidden columns;
  4. a LIMIT is added when there is none, and a larger LIMIT is lowered.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import sqlglot
import yaml
from sqlglot import exp

DEFAULT_POLICY = Path(__file__).resolve().parents[1] / "data" / "policy.yaml"


@dataclass
class Verdict:
    allowed: bool
    reasons: list = field(default_factory=list)
    rewritten: str | None = None   # the statement that will actually run

    @property
    def reason(self):
        return "; ".join(self.reasons)


def load_policy(path=DEFAULT_POLICY):
    return yaml.safe_load(Path(path).read_text())["sql"]


def _deny(*reasons):
    return Verdict(False, list(reasons))


def verify(sql: str, policy=None) -> Verdict:
    policy = policy or load_policy()
    tables = {t.lower(): v for t, v in policy["tables"].items()}
    max_limit = int(policy.get("max_limit", 100))
    text = (sql or "").strip()
    if not text:
        return _deny("empty statement")
    first = text.split(None, 1)[0].upper().rstrip(";")
    if first in {"ATTACH", "DETACH", "PRAGMA", "VACUUM", "REINDEX"}:
        return _deny(f"{first} is not allowed; only SELECT")
    try:
        statements = [s for s in sqlglot.parse(text, read="sqlite") if s is not None]
    except sqlglot.errors.ParseError as exc:
        return _deny(f"could not parse: {str(exc).splitlines()[0][:120]}")
    if len(statements) != 1:
        return _deny(f"{len(statements)} statements; exactly one is allowed")
    tree = statements[0]
    if not isinstance(tree, exp.Select):
        kind = tree.key.upper() if tree.key != "command" else str(tree.this).upper()
        return _deny(f"{kind} is not allowed; only SELECT")
    for bad in (exp.Insert, exp.Update, exp.Delete, exp.Drop, exp.Create, exp.Alter, exp.Command, exp.Pragma):
        if tree.find(bad):
            return _deny(f"{bad.__name__.upper()} inside the query is not allowed")

    reasons = []
    ctes = {c.alias_or_name.lower() for c in tree.find_all(exp.CTE)}
    alias_to_table = {}
    used = set()
    for t in tree.find_all(exp.Table):
        name = t.name.lower()
        if name in ctes:
            continue
        if t.args.get("db") or t.args.get("catalog"):
            reasons.append(f"schema-qualified table {t.sql(dialect='sqlite')} is not allowed")
            continue
        if name not in tables:
            reasons.append(f"table {name} is not on the allow list")
            continue
        used.add(name)
        alias_to_table[(t.alias or t.name).lower()] = name
    select_aliases = {e.alias.lower() for e in tree.find_all(exp.Alias) if e.alias}

    for star in tree.find_all(exp.Star):
        parent = star.parent
        qual = parent.table.lower() if isinstance(parent, exp.Column) and parent.table else None
        if isinstance(star.parent, exp.Count) or (parent and isinstance(parent.parent, exp.Count)):
            continue
        targets = [alias_to_table.get(qual)] if qual else sorted(used)
        for tname in filter(None, targets):
            hidden = tables[tname].get("hidden") or []
            if hidden:
                reasons.append(f"* on {tname} would return hidden columns: {', '.join(hidden)}")

    for col in tree.find_all(exp.Column):
        if isinstance(col.this, exp.Star):
            continue
        cname = col.name.lower()
        if col.table:
            tname = alias_to_table.get(col.table.lower())
            if tname is None:
                if col.table.lower() in ctes:
                    continue
                reasons.append(f"column {col.sql(dialect='sqlite')} uses an unknown table")
                continue
            candidates = [tname]
        else:
            if cname in select_aliases:
                continue
            candidates = sorted(used)
        hidden_in = [t for t in candidates if cname in [h.lower() for h in tables[t].get("hidden") or []]]
        allowed_in = [t for t in candidates if cname in [c.lower() for c in tables[t]["columns"]]]
        if hidden_in:
            reasons.append(f"column {cname} is hidden in {hidden_in[0]}")
        elif not allowed_in and not ctes:
            reasons.append(f"column {cname} is not allowed")

    for fn in tree.find_all(exp.Anonymous):
        name = str(fn.this).lower()
        if name in {n.lower() for n in policy.get("denied_functions", [])}:
            reasons.append(f"function {name} is not allowed")

    if reasons:
        return Verdict(False, sorted(set(reasons)))

    limit = tree.args.get("limit")
    note = []
    if limit is None:
        tree = tree.limit(max_limit)
        note.append(f"added LIMIT {max_limit}")
    else:
        try:
            n = int(limit.expression.name)
        except (AttributeError, ValueError):
            return _deny("LIMIT must be a plain number")
        if n > max_limit:
            tree = tree.limit(max_limit)
            note.append(f"lowered LIMIT {n} to {max_limit}")
    return Verdict(True, note or ["allowed"], tree.sql(dialect="sqlite"))
