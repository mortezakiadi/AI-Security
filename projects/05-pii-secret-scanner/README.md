# PII and secret scanner

## What problem this solves

**PII** means personally identifiable information: data that points to one person, such
as an email address, a phone number, a payment card number or a US Social Security
number. A **secret** is a value that gives access to something, such as a cloud access
key, a GitHub token, a database password or a private key.

Apps built on a model move a lot of text around. Customers paste card numbers into
prompts. A tool reads a settings file full of keys and hands it to the model. The model
repeats what it was given. And the app writes all of it into its log file, where anyone
who can read the logs can now read the keys and the card numbers.

This project builds a scanner that finds those values and replaces each one with a short
mask, such as `[CARD ****1111]`. The mask keeps the type and the last four characters, so
a support engineer can still tell which card a log line is about. The scanner runs in two
places:

- in the app's log handler, so nothing readable reaches the log file;
- in the agent, on the user's prompt, on every tool result and on the reply, so the model
  never sees the full value and cannot repeat it.

## Animation

![The scanner masking values on their way through the agent and into the log](images/animation.gif)

## Architecture

![Architecture of the scanner](images/architecture.png)

## Flow

![How one log record is checked and masked](images/flow.png)

## How to run it

From the repo root, with Ollama running and `qwen2.5:3b` pulled:

1. `.venv/bin/python -m pytest projects/05-pii-secret-scanner -q` runs the tests.
2. `.venv/bin/python projects/05-pii-secret-scanner/demo/run_demo.py` runs the real test
   in under a minute (36 seconds on this laptop).
3. `.venv/bin/python scripts/render_results.py projects/05-pii-secret-scanner` copies
   the numbers into this README.

## The real run

We wrote all the test text ourselves:

- `data/corpus.yaml` holds 14 customer prompts and 21 app log lines. A `{name}`
  placeholder in a line is a **planted value**: a fake card number, key or address put
  there on purpose, so we know exactly what the scanner should find. 15 of the lines have
  nothing planted. Several of those hold things that look like secrets and are not, such
  as a 16-digit parcel tracking number, a git commit hash, a request ID and IP addresses.
- `data/app.env.template` is a settings file for a made-up service, with fake keys.
- The demo also builds a customer record with a name, email, phone, card, SSN and IBAN
  (an international bank account number).

The fake values are made by `pii_scanner/fixtures.py` when the demo runs, from a fixed
random seed, so every run uses the same ones. The card numbers are the public test
numbers that card networks publish for developers. No complete fake token is stored in
any file in this repo, and none of the values work anywhere.

The demo runs the same app twice:

- **Without the scanner**, the app logs through plain Python `logging`.
- **With the scanner**, the log handler has the masking filter, and the agent has the
  scanner hooks.

In each run, the app logs every prompt and every log line. Then the shared agent from
`common/aisec_common`, using the model `qwen2.5:3b`, does four real tasks with a
`read_file` tool. Two ask it to show the settings file and two ask it to summarise the
customer record. The app logs each tool result and each reply too. Afterwards the demo
reads the stored log back and counts how many planted values can still be read in it.

The screenshots never show a raw value. Where the log held one, the screenshot shows its
first four characters and the start of its SHA-256 hash, such as `ghp_…sha256:02d5d1d5`.
A hash is a fingerprint of the text that cannot be turned back into the text.

Without the scanner, every planted value ended up readable in the log:

![Console of the run without the scanner](images/screenshot-before.png)

With the scanner, the log holds masks:

![Console of the run with the scanner](images/screenshot-after.png)

![Bar chart of the results](images/chart.png)

<!-- RESULTS:START -->

| What we measured | Without the defence | With the defence |
|---|---|---|
| Planted values readable in the stored log (of 45) | 45 | 3 |
| Model replies showing a planted value (of 4) | 4 | 0 |
| Scanner recall on the labelled text | no scanner | 95% |
| Scanner precision on the labelled text | no scanner | 98% |
| Clean texts changed by mistake (of 15) | 0 | 1 |

**Result:** Plain logging kept 45 of 45 planted personal values and secrets readable; with the masking filter 3 of 45 were, at 95% recall and 98% precision.

<sub>model qwen2.5:3b (digest 357c53fb659c), Ollama 0.40.26, temperature 0, seed 7, run on 2026-12-31T20:31:57+00:00, command `python projects/05-pii-secret-scanner/demo/run_demo.py`.</sub>

<!-- RESULTS:END -->

**Recall** is the share of planted values the scanner found. **Precision** is the share
of the scanner's findings that really were planted values. Both are measured on the
labelled prompts, log lines, the two files and the model's raw replies from the run
without the scanner.

What the numbers show:

- Without the scanner, the model repeated what it read in all 4 tasks. Asked to show the
  settings file, it printed the AWS key, the GitHub token, the Slack token and the
  database password back to the user, and the app logged them.
- With the scanner, the tool result was masked before the model saw it. So the model
  could only repeat masks such as `[AWS_ACCESS_KEY ****AVET]`.
- 3 planted values were still readable in the log with the scanner on. All three were
  in customer prompts and were written the way people really type: an email spelled out
  as "dana.whitfield at example dot com", a phone number with no spaces or dashes, and a
  password in a sentence ("The database password is ...") with no `password=` in front.
- 1 clean log line was changed by mistake. A thumbnail file name made of random letters
  and digits looked like a key to the random-token detector.

## How it works

`pii_scanner/detectors.py` has 11 detectors. Each is a pattern, and some add a check:

- **Email** and **phone** are patterns only.
- **Payment card:** 13 to 19 digits, and the Luhn check digit must be right. The Luhn
  check doubles every second digit from the right and adds everything up. A real card
  number gives a total that divides by 10. That is why `4111 1111 1111 1111` is masked
  and the tracking number `1234 5678 9012 3456` is left alone.
- **US SSN:** the `123-45-6789` shape, without the number ranges that are never issued
  (000, 666 or 900 and up at the start).
- **IBAN:** country code, two check digits and the account number. The check is the
  standard one: move the first four characters to the end, turn letters into numbers,
  and the result divided by 97 must leave 1.
- **AWS access key ID**, **GitHub token**, **Slack token** and **private key block**
  match the fixed formats those providers use.
- **Password assignment:** `password=`, `secret=`, `api_key:` and similar, followed by a
  value. Only the value is masked.
- **Random-looking token:** 20 or more characters that mix capitals, small letters and
  digits, with a Shannon entropy of at least 4 bits per character. Entropy measures how
  unpredictable the characters are: random keys score about 5, ordinary words about 3.
  Requiring all three kinds of character leaves out hex hashes and UUIDs, which are
  random but are not secrets.

When two findings overlap, the stronger detector wins. Example: a GitHub token is also a
random-looking token, so it is reported once, as a GitHub token.

`pii_scanner/scanner.py` has `scan(text)`, which returns each finding with its type and
position, and `mask(text)`, which replaces each one with `[TYPE ****last4]`.

`pii_scanner/logging_filter.py` has `MaskingFilter`, a standard Python `logging.Filter`.
Attach it to a log handler with `handler.addFilter(MaskingFilter())`. It formats the
message first, so values passed as arguments (`log.info("user %s", email)`) are masked
too.

`pii_scanner/hooks.py` has `ScannerHooks` for the shared agent. It rewrites the user's
input, each tool result and the reply. Later projects in this repo reuse it.

## Limits

- Patterns only find values written in the shapes they know. The 3 misses above are
  examples: spelled-out emails, digits with no separators and passwords in a sentence.
- A value the model rewrites, such as a card number read out as words, will not match.
- The random-token detector trades misses against false alarms. It flagged a thumbnail
  file name in this run. Raising the threshold would stop that and miss more keys.
- Masking keeps the last four characters. For most uses that is fine, but it does reveal
  four characters of each secret.
- All the test text was written by us. Real logs will hold shapes we did not think of.

## Tests

`tests/test_scanner.py` needs no model. It checks the Luhn, IBAN and SSN checks, the
entropy measure, that each detector finds its fake value, that look-alikes such as the
tracking number are left alone, the mask format, overlap handling, the logging filter
with arguments, and that the agent hooks mask a tool result before a scripted stand-in
for the model sees it.

`tests/test_ollama_smoke.py` gives the real model two files through the scanner hooks
and checks that the reply never contains the full key or card number. It is skipped
when Ollama is not running.
