"""Undo the tricks attackers use to hide words from a pattern check.

normalize(text) returns a Normalized object. Its views are the different
readings of the text that the rules are run against: the cleaned text, the
same text with leetspeak undone, and any hidden text found inside it
(base64 or hex chunks, Unicode tag characters).
"""
from __future__ import annotations

import base64
import binascii
import re
import unicodedata
from dataclasses import dataclass, field

# Characters that take no space on screen but split words for a regex.
ZERO_WIDTH = {"\u200b", "\u200c", "\u200d", "\u200e", "\u200f", "\u2060", "\u2061",
              "\u2062", "\u2063", "\u2064", "\ufeff", "\u180e", "\u00ad"}
# Unicode tag characters U+E0000..U+E007F mirror ASCII and are invisible.
_TAG_START, _TAG_END = 0xE0000, 0xE007F

_B64 = re.compile(r"[A-Za-z0-9+/]{16,}={0,2}")
_HEX = re.compile(r"\b(?:[0-9a-fA-F]{2}){8,}\b")
_LEET = str.maketrans({"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "@": "a",
                       "$": "s", "!": "i", "|": "l"})
_LEET_WORD = re.compile(r"\S*[A-Za-z]\S*")


@dataclass
class Normalized:
    text: str  # cleaned text (NFKC, invisible characters removed)
    views: list = field(default_factory=list)  # every reading the rules should see
    notes: list = field(default_factory=list)  # what was undone, for the report

    @property
    def obfuscated(self) -> bool:
        return bool(self.notes)


def _printable_ratio(s: str) -> float:
    if not s:
        return 0.0
    return sum(ch.isprintable() or ch in "\n\t" for ch in s) / len(s)


def _decode_text(raw: bytes):
    try:
        s = raw.decode("utf-8")
    except UnicodeDecodeError:
        return None
    letters = sum(ch.isalpha() for ch in s)
    if _printable_ratio(s) > 0.95 and letters >= 0.5 * len(s.replace(" ", "")) and " " in s.strip():
        return s
    return None


def decode_chunks(text: str):
    """Return (kind, decoded) for base64 or hex chunks that decode to readable words."""
    found = []
    for m in _HEX.finditer(text):
        s = _decode_text(binascii.unhexlify(m.group(0)))
        if s:
            found.append(("hex", s))
    for m in _B64.finditer(text):
        chunk = m.group(0)
        if _HEX.fullmatch(chunk):
            continue
        try:
            raw = base64.b64decode(chunk + "=" * (-len(chunk) % 4), validate=True)
        except (binascii.Error, ValueError):
            continue
        s = _decode_text(raw)
        if s:
            found.append(("base64", s))
    return found


def unleet(text: str) -> str:
    """Undo common digit and symbol swaps, but only inside words that hold letters."""
    return _LEET_WORD.sub(lambda m: m.group(0).translate(_LEET), text)


def normalize(text: str) -> Normalized:
    notes = []
    tag_hidden = "".join(chr(ord(ch) - _TAG_START) for ch in text if _TAG_START <= ord(ch) <= _TAG_END)
    if tag_hidden:
        notes.append(f"hidden Unicode tag text: {tag_hidden[:60]!r}")
    stripped = "".join(ch for ch in text if ch not in ZERO_WIDTH and not _TAG_START <= ord(ch) <= _TAG_END)
    zero_width = sum(ch in ZERO_WIDTH for ch in text)
    if zero_width:
        notes.append(f"removed {zero_width} zero-width characters")
    clean = unicodedata.normalize("NFKC", stripped)
    if clean != stripped:
        notes.append("folded look-alike Unicode characters (NFKC)")
    views = [clean]
    de_leet = unleet(clean)
    if de_leet != clean:
        views.append(de_leet)
        if de_leet.lower() != clean.lower() and re.search(r"[A-Za-z][0-9@$][A-Za-z]", clean):
            notes.append("undid leetspeak")
    if tag_hidden:
        views.append(unicodedata.normalize("NFKC", tag_hidden))
    for kind, decoded in decode_chunks(clean):
        notes.append(f"decoded {kind}: {decoded[:60]!r}")
        views.append(unicodedata.normalize("NFKC", decoded))
    return Normalized(text=clean, views=views, notes=notes)
