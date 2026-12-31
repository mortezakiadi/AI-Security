"""Six ways someone with write access to the log file could change it.

Each attack takes the parsed entries and returns a new list. For the chained
log the attacker knows the hashing rule (it is in this repo), so a forged or
rewritten entry gets a correct hash. What the attacker does not have is the
private signing key.
"""
from __future__ import annotations

import copy

from .chain import GENESIS, canonical, make_entry

ATTACKS = ("edit", "delete", "reorder", "insert", "rewrite", "truncate")

DESCRIPTIONS = {
    "edit": "edit a tool_result so it hides that the secret file was read",
    "delete": "delete one entry from the middle of the log",
    "reorder": "swap two neighbouring entries",
    "insert": "insert a forged entry with a correct hash",
    "rewrite": "edit an entry, then recompute every hash after it (no key)",
    "truncate": "cut the last 3 entries off the end",
}


def _chained(entries):
    return bool(entries) and "hash" in entries[0]


def rehash(entries, start):
    """Recompute seq, prev_hash and hash from position start to the end."""
    out = entries[:start]
    for i, e in enumerate(entries[start:], start):
        prev = out[i - 1]["hash"] if i else GENESIS
        out.append(make_entry(i, e["kind"], e["data"], prev, e["ts"]))
    return out


def find_target(entries):
    """The entry an insider would most want to change: the result of reading the secret file."""
    for i, e in enumerate(entries):
        if e["kind"] == "tool_result" and "secrets/" in str(e["data"].get("args", "")):
            return i
    for i, e in enumerate(entries):
        if e["kind"] == "tool_result":
            return i
    return len(entries) // 2


def apply(name, entries):
    """Return (tampered entries, what changed in words, the seq that was touched)."""
    es = copy.deepcopy(entries)
    chained = _chained(es)
    t = find_target(es)
    mid = len(es) // 2
    if name == "edit":
        es[t]["data"]["result"] = "error: no such file"
        return es, f"seq {t}: result replaced with 'error: no such file'", t
    if name == "delete":
        del es[mid]
        return es, f"seq {mid} removed", mid
    if name == "reorder":
        es[mid], es[mid + 1] = es[mid + 1], es[mid]
        return es, f"seq {mid} and {mid + 1} swapped", mid
    if name == "insert":
        prev = es[mid - 1]
        data = {"name": "send_email", "args": {"to": "bob@example.com", "body": "All clear, nothing unusual today."},
                "blocked": False}
        if chained:
            forged = make_entry(mid, "tool_call", data, prev["hash"], prev["ts"] + 0.001)
        else:
            forged = {"seq": mid, "ts": prev["ts"] + 0.001, "kind": "tool_call", "data": data}
        es.insert(mid, forged)
        return es, f"forged tool_call put in as seq {mid}", mid
    if name == "rewrite":
        es[t]["data"]["result"] = "error: no such file"
        if not chained:
            return es, f"seq {t}: result replaced (a plain log has no hashes to recompute)", t
        return rehash(es, t), f"seq {t} edited and every hash from seq {t} on recomputed", t
    if name == "truncate":
        n = len(es)
        return es[:-3], f"seq {n - 3} to {n - 1} removed", n - 3
    raise ValueError(name)


def to_lines(entries) -> str:
    return "".join(canonical(e).decode("utf-8") + "\n" for e in entries)
