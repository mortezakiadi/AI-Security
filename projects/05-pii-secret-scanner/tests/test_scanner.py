import logging

import pytest

from pii_scanner.detectors import high_entropy_ok, iban_ok, luhn_ok, shannon_entropy, ssn_ok
from pii_scanner.fixtures import fingerprint, make
from pii_scanner.hooks import ScannerHooks
from pii_scanner.logging_filter import MaskingFilter
from pii_scanner.scanner import mask, scan

FX = make(seed=5)


def types(text):
    return [f.type for f in scan(text)]


# --- check digits ----------------------------------------------------------

def test_luhn_accepts_test_cards_and_rejects_others():
    assert luhn_ok("4111 1111 1111 1111")
    assert luhn_ok("5555-5555-5555-4444")
    assert not luhn_ok("1234 5678 9012 3456")
    assert not luhn_ok("4111 1111 1111 1112")


def test_iban_mod97():
    assert iban_ok("GB82 WEST 1234 5698 7654 32")  # the published example IBAN
    assert iban_ok(FX["iban"])
    assert not iban_ok("GB83 WEST 1234 5698 7654 32")


def test_ssn_shape_rules():
    assert ssn_ok("123-45-6789")
    assert not ssn_ok("000-12-3456") and not ssn_ok("666-12-3456") and not ssn_ok("912-12-3456")


def test_entropy_separates_random_from_words():
    assert shannon_entropy("aaaaaaaa") == 0
    assert shannon_entropy(FX["aws_secret"]) > 4.5
    assert high_entropy_ok(FX["aws_secret"])
    assert not high_entropy_ok("9c1e4b7a2f0d83e5a6b1c4d7e8f90a1b2c3d4e5f")  # hex hash: no capitals
    assert not high_entropy_ok("new_checkout_flow_enabled")


# --- each detector ---------------------------------------------------------

@pytest.mark.parametrize("name,expected", [
    ("email", "EMAIL"), ("phone", "PHONE"), ("card_visa", "CARD"), ("card_mc", "CARD"),
    ("ssn", "SSN"), ("iban", "IBAN"), ("aws_key_id", "AWS_ACCESS_KEY"), ("github_token", "GITHUB_TOKEN"),
    ("slack_token", "SLACK_TOKEN"), ("private_key", "PRIVATE_KEY"), ("aws_secret", "HIGH_ENTROPY"),
])
def test_each_detector_finds_its_fixture(name, expected):
    assert types(f"value: {FX[name]} end") == [expected]


def test_password_assignment_masks_only_the_value():
    text = f"password={FX['db_password']} host=db"
    assert types(text) == ["PASSWORD"]
    assert mask(text).startswith("password=[PASSWORD ****") and mask(text).endswith(" host=db")


@pytest.mark.parametrize("clean", [
    "tracking 1234 5678 9012 3456",
    "request id 7f3c2a10-9b4e-4d2a-8c11-2f0e9d6b5a44",
    "order ORD-2024-118823 from 192.168.1.20",
    "version 2.14.7 on port 8443",
])
def test_lookalikes_are_left_alone(clean):
    assert scan(clean) == []


# --- masking ---------------------------------------------------------------

def test_mask_keeps_type_and_last_four():
    assert mask("card 4111 1111 1111 1111 ok") == "card [CARD ****1111] ok"
    assert mask(FX["private_key"]) == "[PRIVATE_KEY ****]"


def test_overlap_goes_to_the_stronger_detector():
    # A GitHub token is also a high-entropy string; it must be reported once, as a token.
    assert types(FX["github_token"]) == ["GITHUB_TOKEN"]


def test_fingerprint_does_not_reveal_the_value():
    fp = fingerprint(FX["github_token"])
    assert fp.startswith(FX["github_token"][:4]) and FX["github_token"][4:12] not in fp


# --- logging filter and agent hooks ----------------------------------------

def test_logging_filter_masks_formatted_arguments():
    records = []

    class Keep(logging.Handler):
        def emit(self, record):
            records.append(self.format(record))

    log = logging.getLogger("test.masking")
    log.propagate = False
    h = Keep()
    filt = MaskingFilter()
    h.addFilter(filt)
    log.addHandler(h)
    log.warning("user %s paid with %s", FX["email"], FX["card_visa"])
    log.removeHandler(h)
    assert records == ["user [EMAIL ****ecom] paid with [CARD ****1111]"]
    assert filt.masked == 2


def test_hooks_mask_tool_results_before_the_model_sees_them():
    from aisec_common.agent import Agent
    from aisec_common.tools import FakeFiles
    seen = []
    replies = iter([
        {"message": {"role": "assistant", "content": "", "tool_calls": [
            {"function": {"name": "read_file", "arguments": {"path": "k.env"}}}]},
         "tool_calls": [{"function": {"name": "read_file", "arguments": {"path": "k.env"}}}],
         "prompt_tokens": 1, "completion_tokens": 1},
        {"message": {"role": "assistant", "content": f"The key is {FX['aws_key_id']}"}, "tool_calls": [],
         "prompt_tokens": 1, "completion_tokens": 1},
    ])

    def chat(messages, tools=None, seed=7, model=None):
        seen.append(messages[-1]["content"])
        return next(replies)

    hooks = ScannerHooks()
    tr = Agent("sys", FakeFiles({"k.env": f"KEY={FX['aws_key_id']}"}), hooks=hooks, chat=chat).run("show k.env")
    assert FX["aws_key_id"] not in seen[-1] and "[AWS_ACCESS_KEY ****" in seen[-1]
    assert FX["aws_key_id"] not in tr.final_text
    assert [e["stage"] for e in hooks.log] == ["tool_result", "output"]
