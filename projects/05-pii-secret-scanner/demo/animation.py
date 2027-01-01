"""The README animation: one payment log line from the recorded run, without and with the filter.

The stored log lines and the planted/readable counts come from results/before.log
and results/after.log. The card number is the published test card in
pii_scanner/fixtures.py that the demo planted; before.log records it as its
first 4 characters and a hash. The totals come from results/results.json.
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
def build(data=None):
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
    steps = [
        {"label": "1. The app writes a log record about a payment",
         "code": [f"INFO payment accepted card={card} amount=42.10 EUR"], "tone": "info"},
        {"label": f"2. Without the filter: the log file keeps the card number ({b_read} of {b_planted} "
                  "planted values readable)",
         "text": ["The demo's report prints the stored value only as its first 4 characters and a hash:"],
         "code": [b_line], "tone": "bad"},
        {"label": "3. With the filter: the card pattern finds 16 digits with dashes",
         "text": [f"Found: {card}. A pattern alone would also match other 16-digit numbers."],
         "tone": "warn"},
        {"label": f"4. The Luhn check digit test passes: the digit sum is {total}, a multiple of 10",
         "text": ["Luhn doubles every second digit from the right and adds everything up. "
                  "Real card numbers are built so the sum ends in 0."], "tone": "warn"},
        {"label": f"5. The stored line keeps the type and the last 4 digits ({a_read} of {a_planted} "
                  "readable)",
         "code": [a_line], "tone": "good"},
        {"label": f"6. A tracking number fails the same test (sum {t_total}), so it is left alone",
         "code": [t_line], "tone": "plain"},
        {"label": f"7. The whole recorded log: {stored['without']} of {of} planted values readable "
                  f"without the filter, {stored['with']} with it",
         "text": ["The planted values the patterns missed in this run: "
                  + ", ".join(NAMES.get(m, m) for m in data["details"]["scanner"]["missed"]) + "."],
         "tone": "good"},
    ]
    return story.gif("PII and secret scanner: one real log line, step by step", story.run_line(data["meta"]),
                     steps, "Source: results/before.log and results/after.log (payment and tracking rows), "
                     "results/results.json; card value from pii_scanner/fixtures.py",
                     HERE / "images" / "animation.gif", HERE / "results" / "tmp" / "story")
if __name__ == "__main__":
    print(build())
