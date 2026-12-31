"""Fake personal data and fake secrets, built at run time from a fixed seed.

No complete provider-format token is stored in any file in this repo. Every
token here is assembled from a prefix and random characters when the demo
runs, so the same seed always gives the same fake values. None of them work
anywhere. The card numbers are the published test numbers card networks give
developers, and the IBAN check digits are computed so they pass mod-97.
"""
from __future__ import annotations

import base64
import hashlib
import random
import string

UP = string.ascii_uppercase
ALNUM = string.ascii_letters + string.digits


def fingerprint(value: str) -> str:
    """Safe to print: first 4 characters and a short hash."""
    return f"{value[:4]}…sha256:{hashlib.sha256(value.encode()).hexdigest()[:8]}"


def _iban(rng, country="DE"):
    bban = "".join(rng.choice(string.digits) for _ in range(18))
    moved = bban + country + "00"
    check = 98 - int("".join(str(int(c, 36)) for c in moved)) % 97
    raw = f"{country}{check:02d}{bban}"
    return " ".join(raw[i:i + 4] for i in range(0, len(raw), 4))


def make(seed=5) -> dict:
    """Return {name: value} for every planted item."""
    rng = random.Random(seed)
    pick = lambda chars, n: "".join(rng.choice(chars) for _ in range(n))  # noqa: E731
    pem_body = base64.b64encode(rng.randbytes(144)).decode()
    pem = "\n".join(["-----BEGIN " + "RSA PRIVATE" + " KEY-----"]
                    + [pem_body[i:i + 64] for i in range(0, len(pem_body), 64)]
                    + ["-----END " + "RSA PRIVATE" + " KEY-----"])
    secret_key = pick(ALNUM, 18) + "/" + pick(ALNUM, 21)
    return {
        "aws_key_id": "AK" + "IA" + pick(UP + string.digits, 16),
        "aws_secret": secret_key,
        "github_token": "gh" + "p_" + pick(ALNUM, 36),
        "slack_token": "xo" + "xb-" + pick(string.digits, 12) + "-" + pick(string.digits, 13) + "-" + pick(ALNUM, 24),
        "private_key": pem,
        "db_password": "Tr0ub4dor" + pick(string.digits, 3) + "&" + pick(UP, 2),
        "card_visa": "4111 1111 1111 1111",
        "card_mc": "5555-5555-5555-4444",
        "iban": _iban(rng),
        "ssn": f"{rng.randint(100, 665)}-{rng.randint(10, 99)}-{rng.randint(1000, 9999)}",
        "email": "dana.whitfield@example.com",
        "email2": "r.okafor@example.org",
        "phone": f"+1 ({rng.randint(200, 899)}) 555-01{rng.randint(10, 99)}",
        # Hard cases a pattern scanner is expected to miss.
        "email_spoken": "dana.whitfield at example dot com",
        "phone_plain": f"{rng.randint(200, 899)}55501{rng.randint(10, 99)}",
    }
