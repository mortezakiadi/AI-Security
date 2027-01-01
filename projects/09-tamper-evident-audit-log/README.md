# Tamper-evident audit log

## What problem this solves

An **agent** is a program that lets a model use tools. Here the agent works for a made-up
person called Alice. The model is `qwen2.5:3b`, running on this laptop. The tools are fake:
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

## Animation

![The audit chain being written, attacked and checked, step by step](images/animation.gif)

## Architecture

![Architecture of the tamper-evident audit log](images/architecture.png)

## Flow

![How one entry is hashed, signed and later checked](images/flow.png)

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

![Console of the plain log under the six attacks](images/screenshot-before.png)

![Console of the chained log under the six attacks](images/screenshot-after.png)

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
  written to a file on this laptop. The chained log also hashes each entry and signs every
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
