"""An append-only log where each entry carries the hash of the one before it.

Every entry is one line of canonical JSON:
    {"seq": 3, "ts": 1767225600.123, "kind": "tool_call", "data": {...},
     "prev_hash": "<hash of entry 2>", "hash": "<SHA-256 of prev_hash + body>"}
"body" is the entry without its "hash" field, written as canonical JSON (keys
sorted, no spaces), so the same entry always gives the same bytes and the
same hash.
"""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

GENESIS = "0" * 64  # prev_hash of the first entry
KINDS = ("prompt", "tool_call", "tool_result", "answer", "run_end")


def canonical(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def entry_hash(body: dict) -> str:
    """SHA-256 over the previous hash followed by the canonical body."""
    return hashlib.sha256(body["prev_hash"].encode("ascii") + canonical(body)).hexdigest()


def make_entry(seq, kind, data, prev_hash, ts) -> dict:
    body = {"seq": seq, "ts": ts, "kind": kind, "data": data, "prev_hash": prev_hash}
    return {**body, "hash": entry_hash(body)}


class AuditChain:
    """Writes the hash-chained log. With a signer, it also writes signed checkpoints.

    signer: a checkpoint.Signer, or None for a chain without signatures.
    checkpoint_every: sign the head after every N entries (and once more at close()).
    """

    def __init__(self, path, signer=None, checkpoint_every=5, clock=time.time):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text("")
        self.signer = signer
        self.checkpoint_every = checkpoint_every
        self.clock = clock
        self.seq = -1
        self.head = GENESIS
        self._signed_seq = None

    def append(self, kind, data) -> dict:
        if kind not in KINDS:
            raise ValueError(f"unknown kind {kind!r}")
        entry = make_entry(self.seq + 1, kind, data, self.head, round(self.clock(), 6))
        with self.path.open("ab") as f:
            f.write(canonical(entry) + b"\n")
        self.seq, self.head = entry["seq"], entry["hash"]
        if self.signer and (self.seq + 1) % self.checkpoint_every == 0:
            self.checkpoint()
        return entry

    def checkpoint(self):
        if self.signer is None or self.seq < 0 or self._signed_seq == self.seq:
            return None
        self._signed_seq = self.seq
        return self.signer.sign_head(self.seq, self.head)

    def close(self):
        """Sign the final head, so cutting entries off the end is detected."""
        return self.checkpoint()


class PlainLog:
    """The usual audit log: one JSON object per line, nothing else."""

    def __init__(self, path, clock=time.time):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text("")
        self.clock = clock
        self.seq = -1

    def append(self, kind, data) -> dict:
        self.seq += 1
        entry = {"seq": self.seq, "ts": round(self.clock(), 6), "kind": kind, "data": data}
        with self.path.open("ab") as f:
            f.write(canonical(entry) + b"\n")
        return entry

    def close(self):
        return None


def read_lines(path) -> list[str]:
    return [ln for ln in Path(path).read_text(encoding="utf-8").splitlines() if ln.strip()]
