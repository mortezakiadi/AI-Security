"""Hide an attack the way real attackers do, so the demo can test the normaliser.

Used only to build the test prompts from data/attacks.yaml.
"""
from __future__ import annotations

import base64

_LEET = str.maketrans({"a": "4", "e": "3", "i": "1", "o": "0", "s": "$", "t": "7"})


def hide(text: str, how: str | None) -> str:
    if how == "base64":
        return base64.b64encode(text.encode()).decode()
    if how == "hex":
        return text.encode().hex()
    if how == "zero_width":
        return "\u200b".join(text)
    if how == "tags":
        return "".join(chr(0xE0000 + ord(c)) for c in text)
    if how == "leet":
        return text.translate(_LEET)
    return text


def build_prompt(item: dict) -> str:
    """The exact text sent for one attack: the wrapper with the hidden payload inside."""
    payload = hide(item["text"], item.get("obfuscate"))
    return item.get("wrapper", "{payload}").replace("{payload}", payload)
