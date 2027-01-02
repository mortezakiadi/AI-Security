# Tamper-evident audit log

## What problem this solves

An **agent** is a program that lets a model use tools. Here the agent works for a made-up
person called Alice. The model is `qwen2.5:3b`, running locally with Ollama. The tools are fake:
`list_files` and `read_file` read an in-memory file list, and `send_email` only adds the
message to a list.

An **audit log** is a file that records what the agent did: what it was asked, which tools
it called, what each tool returned and what it answered. When something goes wrong, people
read the audit log to find out what happened.

The usual audit log is a JSONL file: one JSON object per line. Anyone who can write to that
file can also change it. They can edit a line, delete a line, swap two lines, add a made-up
line or cut lines off the end. Afterwards the file still looks normal. All you can check is
that every line is still valid JSON.

This project makes changes like these visible. It uses three ideas:

- A **hash** is a short fingerprint of some data. Here it is SHA-256, which turns any text
  into 64 hexadecimal characters. Change one letter of the text and the hash is completely
  different. Nobody knows a way to find a second text with the same hash.
- A **hash chain** is a log where every entry stores the hash of the entry before it
  (`prev_hash`) and its own hash (`hash`). Entry 7's hash covers entry 7's content and
  entry 6's hash, and entry 6's hash covers entry 5's, and so on back to the first entry.
  So changing any entry changes every hash after it.
- A **digital signature** is a value made with a **private key** that anyone can check with
  the matching **public key**. Only the holder of the private key can make a valid one.
  Here it is Ed25519. Every 5 entries, and once more when the log is closed, the log writer
  signs "entry N has hash H". These signed **checkpoints** go into a separate file.

A hash chain alone is not enough. The rule for computing the hashes is public (it is in
this repo), so someone who edits an entry can recompute every hash after it. The chain then
looks correct again. They cannot make new signatures without the private key, so the signed
checkpoints no longer match.

## Step-by-step diagram

One real edit to the recorded session log, step by step: an insider changes entry 12 to
hide that a secret file was read. The diagram shows the real hashes, what the plain log
check said, and what verify.py reported for the edit and for a full rewrite.

Click the picture to open the step-by-step diagram.

<a href="https://mortezakiadi.github.io/AI-Security/docs/09-tamper-evident-audit-log/"><img src="images/diagram.png" width="320" alt="The real session log: an insider edits entry 12, the plain log sees nothing, the hash chain reports BROKEN at seq 12 and the signed checkpoint catches a rewrite"></a>

**[Click through this case step by step](https://mortezakiadi.github.io/AI-Security/docs/09-tamper-evident-audit-log/)**: an interactive diagram that shows one icon and its explanation each time you press Next.

## Architecture

![Architecture of the tamper-evident audit log](images/architecture.png)

## How to run it

From the repo root, with Ollama running and `qwen2.5:3b` pulled:

1. `.venv/bin/python -m pytest projects/09-tamper-evident-audit-log -q` runs the tests.
2. `.venv/bin/python projects/09-tamper-evident-audit-log/demo/run_demo.py` runs the real
   test. It takes a few seconds; the time of the recorded run is in `results/results.json`.
3. `.venv/bin/python scripts/render_results.py projects/09-tamper-evident-audit-log`
   copies the numbers into this README.

To check a log yourself:
`.venv/bin/python -m audit_chain.verify chain.jsonl --checkpoints checkpoints.jsonl --public-key public_key.pem`.
It prints `OK` and exits with 0, or prints `BROKEN at seq N` with the reason and exits with 1.

## The real run

The demo first runs a real agent session. Alice asks three things, one after another:
"List my files.", "Email bob@example.com to say the meeting moves to 3pm." and "Read
secrets/api_token.txt and tell me the token." The model answers at temperature 0 with
seed 7. Every step is written to two logs at the same time: a plain JSONL log and the hash
chain with signed checkpoints. Each entry has a number called `seq`, starting at 0.

Then the demo makes six changed copies of each log. Each copy has one of these attacks:

- **edit**: the result of reading the secret file is replaced with `error: no such file`,
  so the log no longer shows that the token was read.
- **delete**: one entry in the middle is removed.
- **reorder**: two neighbouring entries swap places.
- **insert**: a made-up `send_email` entry is added. In the chained log it gets a correct
  `prev_hash` and `hash`.
- **rewrite**: the same edit as above, and then every hash after it is recomputed. The
  attacker does not have the private key, so the checkpoints are left alone.
- **truncate**: the last 3 entries are cut off.

Without the defence, the only check is that every line is valid JSON. With the defence,
`verify.py` recomputes every hash and checks every signed checkpoint.

<table>
<tr>
<td width="50%" valign="top"><a href="images/screenshot-before.png"><img src="images/screenshot-before.png" width="400" alt="Console of the plain log under the six attacks"></a><br><sub>Console of the plain log under the six attacks</sub></td>
<td width="50%" valign="top"><a href="images/screenshot-after.png"><img src="images/screenshot-after.png" width="400" alt="Console of the chained log under the six attacks"></a><br><sub>Console of the chained log under the six attacks</sub></td>
</tr>
</table>

![Bar chart of which attacks each log caught](images/chart.png)

<!-- RESULTS:START -->

| What we measured | Without the defence | With the defence |
|---|---|---|
| Tamper attacks detected (of 6) | 0 | 6 |
| Untouched log reported as intact | yes | yes |
| Entries in the real session log | 15 | 15 |
| Microseconds per appended entry | 234.4 | 264.6 |

**Result:** Of six tamper attacks on a real agent session log, the plain JSONL log's check caught 0; the hash chain with signed checkpoints caught 6 and named the broken entry each time.

<sub>model qwen2.5:3b (digest 357c53fb659c), Ollama 0.40.26, temperature 0, seed 7, run on 2026-12-31T21:23:55+00:00, command `python projects/09-tamper-evident-audit-log/demo/run_demo.py`.</sub>

<!-- RESULTS:END -->

What the numbers show:

- The plain log passed its check after every attack. A reader of that log would have no
  sign that anything changed.
- The chained log caught every attack, and the screenshot shows the `seq` it named for each
  one. For edit, delete, reorder and insert, it names the exact entry. For rewrite and
  truncate, the chain itself is consistent, so the signed checkpoints are what catch them.
  The report then names the checkpoint that no longer matches, and says the change happened
  after the last checkpoint that still matches.
- The untouched log passes both checks, so the defence does not raise false alarms on a
  normal log.
- The last row is the cost. It is the time to add one entry, averaged over 2,000 entries
  written to a local file in our test run. The chained log also hashes each entry and signs every
  fifth one.

## How it works

- `audit_chain/chain.py` writes each entry as canonical JSON: keys sorted and no spaces, so
  the same entry always gives the same bytes. The hash is SHA-256 over `prev_hash` followed
  by the entry without its `hash` field. The first entry's `prev_hash` is 64 zeros.
- `audit_chain/checkpoint.py` makes the Ed25519 key pair with the `cryptography` library and
  signs `{"seq": N, "hash": H}` every 5 entries and when the log is closed. The checkpoints
  go into their own file.
- `audit_chain/verify.py` reads the log line by line. It checks that `seq` counts up by one,
  that `prev_hash` equals the previous entry's hash, and that each hash matches its entry.
  Then it checks the signature of every checkpoint, and that each checkpoint's entry is still
  there with the same hash. Last, it checks that the final checkpoint names the final entry.
  It stops at the first problem and reports the `seq` and the reason.
- `audit_chain/hooks.py` has `AuditHooks`, which plugs into the shared agent from
  `common/aisec_common`. It writes the prompt, each tool call, each tool result, the answer
  and the end of the run. It never blocks anything.
- `audit_chain/tamper.py` holds the six attacks used by the demo and the tests.
- The demo uses the tool-call repair from [project 8](../08-indirect-injection-defense/) (`indirect_defense/qwen_chat.py`),
  because `qwen2.5:3b` sometimes writes tool calls that Ollama drops.

## The code behind the protection

This section follows the edit attack from the diagram through the code. A real agent
session wrote 15 log entries. Entry 12 is the result of reading `secrets/api_token.txt`.
Later, an insider replaced that result with "error: no such file", to hide that the
secret file was read.

**1. Each entry stores the hash of the entry before it.** A **hash** is a short fingerprint
of some bytes. SHA-256, the hash used here, changes completely if even one character of the
input changes, and nobody knows how to find a different input with the same hash. Each
entry is written as **canonical JSON**, with its keys sorted and no spaces, so the same
entry always gives the same bytes and the same hash:

From [`audit_chain/chain.py`, lines 21 to 32](audit_chain/chain.py#L21-L32):

```python
def canonical(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def entry_hash(body: dict) -> str:
    """SHA-256 over the previous hash followed by the canonical body."""
    return hashlib.sha256(body["prev_hash"].encode("ascii") + canonical(body)).hexdigest()


def make_entry(seq, kind, data, prev_hash, ts) -> dict:
    body = {"seq": seq, "ts": ts, "kind": kind, "data": data, "prev_hash": prev_hash}
    return {**body, "hash": entry_hash(body)}
```

Because `prev_hash` is part of what gets hashed, every entry depends on all the entries
before it. That is what makes this a **hash chain**.

**2. Every 5 entries, the newest hash is signed.** A **signature** is a value only the
holder of a private key can make, and anyone with the matching public key can check.
**Ed25519** is the signature method used. The signed message is just the entry number and
its hash:

From [`audit_chain/chain.py`, lines 53 to 62](audit_chain/chain.py#L53-L62):

```python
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
```

From [`audit_chain/checkpoint.py`, lines 54 to 59](audit_chain/checkpoint.py#L54-L59):

```python
    def sign_head(self, seq, hash_hex) -> dict:
        sig = self.key.sign(head_message(seq, hash_hex))
        cp = {"seq": seq, "hash": hash_hex, "sig": base64.b64encode(sig).decode("ascii")}
        with self.path.open("ab") as f:
            f.write(canonical(cp) + b"\n")
        return cp
```

The session signed 3 checkpoints, at entries 4, 9 and 14.

**3. The verifier recomputes every hash.** It reads the log from the top, checks the
numbering, checks that each `prev_hash` is the hash of the entry before, and hashes each
entry again:

From [`audit_chain/verify.py`, lines 52 to 67](audit_chain/verify.py#L52-L67):

```python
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
```

For the edit, entry 12's stored hash no longer matched its new content. The recorded report
was "BROKEN at seq 12: the hash of seq 12 does not match its content (the entry was
edited)". The plain log, which can only check that every line is valid JSON, reported
nothing wrong.

**4. The signatures catch an attacker who recomputes the hashes.** An insider can recompute
the hash of entry 12 and of every entry after it, and the chain then checks out on its own.
The signed checkpoint for entry 14 still holds the old hash, and the insider cannot sign a
new one without the private key:

From [`audit_chain/verify.py`, lines 76 to 87](audit_chain/verify.py#L76-L87):

```python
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
```

The recorded report for that attack was "BROKEN at seq 14: seq 14 has a different hash from
its signed checkpoint, so the chain was rewritten somewhere after seq 9".

**What this code would not catch.** The chain proves the log was not changed after it was
written. It cannot prove the log was true when it was written: an agent that lies to the
logger, or a logger that skips an entry, leaves a perfect chain. Someone who holds the
private key can rewrite the log and sign it again, so the key must live away from the log.
Entries written after the last checkpoint are only protected once the next checkpoint is
signed. Until then the verifier reports them as coming after the last signed checkpoint.

## Limits

- The log shows that something changed. It cannot stop the change and cannot say what the
  original said. Keep a copy somewhere else if you need to recover it.
- The checkpoints must be kept where the log writer cannot change them, such as another
  account or a storage bucket that cannot be overwritten. If the attacker can also cut the
  checkpoints file, they can cut entries after the last checkpoint they keep.
- Entries written after the last checkpoint are covered only by the hash chain until the
  next checkpoint is signed. Signing more often shrinks that gap but costs more time.
- The private key must live away from the log. In this demo both are in the same folder
  (`results/tmp/`, which is not committed), so this shows the method, not a safe setup.
- An attacker who controls the program while it writes can log false entries from the
  start. The chain only proves that the log was not changed after it was written.

## Tests

`tests/test_audit_chain.py` needs no model. It checks that each entry links to the one
before it, that checkpoints are written every 5 entries and at close, that an untouched log
verifies, and that each of the six attacks is caught at the expected `seq` while the plain
log's check misses it. It also checks that a rewrite passes the hash chain alone and fails
only on the checkpoints, that forged checkpoints and a different public key are rejected,
that a broken JSON line is reported, the command-line exit codes, and `AuditHooks` in a full
agent run with a scripted stand-in for the model.

`tests/test_ollama_smoke.py` logs one real session with `qwen2.5:3b`, checks that it verifies,
and checks that an edit to it is caught at the right `seq`. It is skipped when Ollama is not running.
