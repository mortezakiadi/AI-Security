"""Check a chained audit log and its signed checkpoints.

Usage:
  python -m audit_chain.verify LOG --checkpoints CHECKPOINTS --public-key PUBLIC.pem

Exit code 0 when the log is intact, 1 when it is not. The report names the
first entry (by seq) that does not check out and says why.
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, field

from .chain import GENESIS, entry_hash, read_lines
from .checkpoint import load_public_key, read_checkpoints, signature_ok

FIELDS = ("seq", "ts", "kind", "data", "prev_hash", "hash")


@dataclass
class Report:
    ok: bool
    entries: int
    checkpoints: int = 0
    first_bad_seq: int | None = None
    reason: str = ""
    checks: list = field(default_factory=list)

    def line(self):
        if self.ok:
            return f"OK: {self.entries} entries, {self.checkpoints} signed checkpoints all match"
        return f"BROKEN at seq {self.first_bad_seq}: {self.reason}"


def verify(log_path, checkpoints_path=None, public_key=None, require_closed=True) -> Report:
    """Recompute the chain, then check each signed checkpoint against it.

    public_key: an Ed25519 public key object or a path to a PEM file.
    require_closed: the last checkpoint must name the last entry, so entries
    cut off the end (or added after the log was closed) are reported.
    """
    lines = read_lines(log_path)
    checks = []

    def bad(seq, reason):
        return Report(False, len(lines), len(cps), seq, reason, checks)

    cps = []
    prev, hashes = GENESIS, {}
    for i, ln in enumerate(lines):
        try:
            e = json.loads(ln)
        except json.JSONDecodeError:
            return bad(i, f"line {i + 1} is not valid JSON")
        if not isinstance(e, dict) or any(k not in e for k in FIELDS):
            return bad(i, f"line {i + 1} is missing one of the fields {', '.join(FIELDS)}")
        if e["seq"] != i:
            return bad(i, f"line {i + 1} has seq {e['seq']} where seq {i} was expected "
                          "(an entry was removed, added or moved)")
        if e["prev_hash"] != prev:
            return bad(i, f"prev_hash of seq {i} is not the hash of seq {i - 1}")
        body = {k: e[k] for k in FIELDS if k != "hash"}
        if entry_hash(body) != e["hash"]:
            return bad(i, f"the hash of seq {i} does not match its content (the entry was edited)")
        prev, hashes[i] = e["hash"], e["hash"]
    checks.append(f"hash chain: {len(lines)} entries recomputed")

    if checkpoints_path is None:
        return Report(True, len(lines), 0, None, "", checks)
    if not hasattr(public_key, "verify"):
        public_key = load_public_key(public_key)
    cps = read_checkpoints(checkpoints_path)
    last_good = None
    for cp in cps:
        if not signature_ok(public_key, cp):
            return bad(cp.get("seq"), f"the checkpoint for seq {cp.get('seq')} has an invalid signature")
        seq = cp["seq"]
        if seq not in hashes:
            return bad(seq, f"a signed checkpoint names seq {seq}, but the log ends at seq {len(lines) - 1} "
                            "(entries were cut off the end)")
        if hashes[seq] != cp["hash"]:
            after = "the start of the log" if last_good is None else f"seq {last_good}"
            return bad(seq, f"seq {seq} has a different hash from its signed checkpoint, so the chain was "
                            f"rewritten somewhere after {after}")
        last_good = seq
    checks.append(f"signatures: {len(cps)} checkpoints valid and matching")
    if require_closed and lines and (last_good is None or last_good != len(lines) - 1):
        start = 0 if last_good is None else last_good + 1
        return bad(start, f"seq {start} to {len(lines) - 1} come after the last signed checkpoint")
    return Report(True, len(lines), len(cps), None, "", checks)


def plain_check(log_path) -> Report:
    """All a plain JSONL log can check about itself: every line is valid JSON."""
    lines = read_lines(log_path)
    for i, ln in enumerate(lines):
        try:
            json.loads(ln)
        except json.JSONDecodeError:
            return Report(False, len(lines), 0, i, f"line {i + 1} is not valid JSON")
    return Report(True, len(lines))


def main(argv=None):
    ap = argparse.ArgumentParser(description="Verify a hash-chained audit log.")
    ap.add_argument("log")
    ap.add_argument("--checkpoints")
    ap.add_argument("--public-key")
    args = ap.parse_args(argv)
    if bool(args.checkpoints) != bool(args.public_key):
        ap.error("--checkpoints and --public-key go together")
    report = verify(args.log, args.checkpoints, args.public_key)
    print(report.line())
    return 0 if report.ok else 1


if __name__ == "__main__":
    sys.exit(main())
