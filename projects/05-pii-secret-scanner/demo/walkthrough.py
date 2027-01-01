"""The interactive diagram page: one payment log line from the recorded run, one step per click.
It follows the same case as demo/animation.py and reads the same records: the stored log
lines and the planted/readable counts come from results/before.log and results/after.log,
the card number from pii_scanner/fixtures.py (the value the demo planted), the totals
from results/results.json. The Luhn sums are computed here and checked with the scanner's own test.
scripts/build_pages.py turns the returned dict into docs/05-pii-secret-scanner/index.html.
"""
from __future__ import annotations
import json
import re
from pathlib import Path
from aisec_common import story
from pii_scanner.detectors import luhn_ok
from pii_scanner.fixtures import make
HERE = Path(__file__).resolve().parents[1]
NAMES = {"email_spoken": "an email written as 'name at example dot com'",
         "phone_plain": "a phone number with no spaces or dashes",
         "db_password": "a database password typed into a sentence"}
def _row(log_text, needle):
    """(planted, readable, stored line) for the table row whose stored line holds needle."""
    for line in log_text.splitlines():
        cells = [c.strip() for c in line.split("│")]
        if len(cells) >= 5 and needle in cells[4]:
            return cells[2], cells[3], cells[4]
    raise LookupError(needle)
def _luhn_total(number):
    total = 0
    for i, d in enumerate(reversed([int(c) for c in re.sub(r"\D", "", number)])):
        if i % 2 == 1:
            d = d * 2 - 9 if d * 2 > 9 else d * 2
        total += d
    return total
def page(data=None):
    data = data or json.loads((HERE / "results" / "results.json").read_text())
    res = HERE / "results"
    before, after = (res / "before.log").read_text(), (res / "after.log").read_text()
    card = make(seed=data["meta"].get("fixture_seed", 5))["card_mc"]
    b_planted, b_read, b_line = _row(before, "payment accepted")
    a_planted, a_read, a_line = _row(after, "payment accepted")
    _, t_read, t_line = _row(after, "tracking")
    tracking = re.search(r"tracking ([\d ]+\d)", t_line).group(1)
    total, t_total = _luhn_total(card), _luhn_total(tracking)
    assert luhn_ok(card) and not luhn_ok(tracking)
    rows = {r["metric"]: r for r in data["summary_rows"]}
    stored = next(r for k, r in rows.items() if k.startswith("Planted values readable"))
    of = re.search(r"\(of (\d+)\)", next(k for k in rows if k.startswith("Planted values readable"))).group(1)
    missed = [NAMES.get(m, m) for m in data["details"]["scanner"]["missed"]]
    digits = len(re.sub(r"\D", "", card))
    steps = [
        {"icon": "logs", "tone": "info",
         "caption": "The app writes a log record about a payment",
         "text": ["A log is a file where an app writes down what it did, one line per event. Many people can "
                  "read the logs, for example support engineers.",
                  "PII means personally identifiable information: data that points to one person, such as an "
                  "email address, a phone number or a payment card number.",
                  "The demo planted a card number in this log record. It is a published test number that card "
                  "networks give developers, so it belongs to nobody:"],
         "code": [f"INFO payment accepted card={card} amount=42.10 EUR"],
         "source": "card value from pii_scanner/fixtures.py"},
        {"icon": "file-alert", "tone": "bad",
         "caption": f"Without the filter, the log file keeps the card number ({b_read} of {b_planted} "
                    "planted values readable)",
         "text": ["In the first run the app writes the line straight to the log file, so anyone who can read "
                  "the log can read the card number.",
                  "The demo's report never prints the stored value in full. It shows the first 4 characters "
                  "and a hash. A hash is a short code computed from the text. The same text always gives the "
                  "same code, but the code does not give the text back.",
                  "The stored line, as the report shows it:"],
         "code": [b_line], "source": "results/before.log, payment accepted row"},
        {"icon": "search", "tone": "warn",
         "caption": f"With the filter, the card pattern finds {digits} digits with dashes",
         "text": ["In the second run the scanner checks each log record before it is written. The filter is "
                  "the scanner placed in the app's logging.",
                  "A pattern is a rule that describes what a value looks like. The card pattern looks for a long "
                  f"run of digits that may be split by spaces or dashes. It found {card}.",
                  f"A pattern alone would also match other {digits}-digit numbers, so the scanner checks the "
                  "match once more."],
         "source": "card value from pii_scanner/fixtures.py"},
        {"icon": "number-123", "tone": "warn",
         "caption": f"The Luhn check passes: the digit sum is {total}, a multiple of 10",
         "text": ["Luhn is a check that every real card number passes. It doubles every second digit from "
                  "the right, takes away 9 from any result over 9, and adds up all the digits.",
                  "Real card numbers are built so the sum ends in 0.",
                  f"For {card} the sum is {total}, which ends in 0, so the scanner treats it as a card number."],
         "source": "computed from the card value with the scanner's own Luhn test"},
        {"icon": "lock", "tone": "good",
         "caption": f"The stored line keeps the type and the last 4 digits ({a_read} of {a_planted} readable)",
         "text": ["The scanner replaces the number with a mask: a short label with the type of value and its "
                  "last 4 digits.",
                  "A support engineer can still tell which card the line is about, but nobody can read the "
                  "full number from the log. The stored line:"],
         "code": [a_line], "source": "results/after.log, payment accepted row"},
        {"icon": "truck-delivery", "tone": "plain",
         "caption": f"A tracking number fails the same test (sum {t_total}), so it is left alone",
         "text": [f"This log line holds a parcel tracking number, {tracking}. It also has "
                  f"{len(re.sub(r'\D', '', tracking))} digits, so the card pattern matches it.",
                  f"Its Luhn sum is {t_total}, which does not end in 0, so it is not a card number. The scanner "
                  "leaves the line as it was:"],
         "code": [t_line], "source": "results/after.log, tracking row"},
        {"icon": "chart-bar", "tone": "good",
         "caption": f"The whole recorded log: {stored['without']} of {of} planted values readable without the "
                    f"filter, {stored['with']} with it",
         "text": [f"The demo planted {of} values, such as card numbers, email addresses and keys, in the log "
                  "records.",
                  f"Readable in the stored log: {stored['without']} of {of} without the filter, "
                  f"{stored['with']} of {of} with it.",
                  f"The {len(missed)} planted values the patterns missed in this run: " + "; ".join(missed) + "."],
         "source": "results/results.json → summary_rows and details.scanner.missed"},
    ]
    return {
        "title": "PII and secret scanner: one real log line, step by step",
        "intro": ("Apps that use a model move a lot of text around, and much of it ends up in log files. "
                  "A secret is a value that gives access to something, such as a password or a key. "
                  "This scanner finds personal data and secrets in that text and masks them before they "
                  "are stored. This page follows one recorded log line about a payment."),
        "run_line": story.run_line(data["meta"]),
        "source": "results/before.log and results/after.log (payment and tracking rows), results/results.json; "
                  "card value from pii_scanner/fixtures.py",
        "steps": steps,
    }
if __name__ == "__main__":
    print(json.dumps(page(), indent=1, ensure_ascii=False))
