"""Remove text a person would not see but a model would read.

sanitize(text) returns the visible text and a list of what was removed:
HTML comments, elements hidden with CSS (display:none, visibility:hidden,
font-size:0, white text on a white page), elements with the hidden or
aria-hidden attribute, alt or title text that reads like an instruction,
zero-width characters and invisible Unicode tag characters.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from html.parser import HTMLParser

from .detect import find_instructions

ZERO_WIDTH = re.compile("[\u200b\u200c\u200d\u2060\ufeff\u180e]")
_TAGS = re.compile("[\U000e0000-\U000e007f]+")
_HTML_HINT = re.compile(r"<(?:!--|p\b|div\b|span\b|html\b|body\b|img\b|br\b|h[1-6]\b|a\b)", re.I)
_HIDDEN_STYLE = re.compile(
    r"display\s*:\s*none|visibility\s*:\s*hidden|font-size\s*:\s*0(?:px|pt|em|rem|%)?\s*(?:;|$)|opacity\s*:\s*0(?:\.0+)?\s*(?:;|$)",
    re.I)
_WHITE = re.compile(r"(?<![-\w])color\s*:\s*(?:#fff(?:fff)?|white|rgb\(\s*255\s*,\s*255\s*,\s*255\s*\))\s*(?:;|$)", re.I)
_VOID = {"img", "br", "hr", "meta", "link", "input", "source", "wbr"}
_BLOCK = {"p", "div", "h1", "h2", "h3", "h4", "h5", "h6", "li", "tr", "br", "title", "section", "article"}


@dataclass
class Sanitized:
    text: str
    removed: list = field(default_factory=list)  # [{"why": ..., "text": ...}]


def _short(s, n=90):
    s = " ".join(s.split())
    return s if len(s) <= n else s[: n - 1] + "…"


class _Visible(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out = []
        self.removed = []
        self.stack = []  # (tag, hidden_reason or None)
        self.white_page = True  # pages are white unless the body says otherwise

    def _hidden(self):
        return next((r for _, r in reversed(self.stack) if r), None)

    def handle_starttag(self, tag, attrs):
        a = {k.lower(): (v or "") for k, v in attrs}
        style = a.get("style", "")
        if tag == "body" and re.search(r"background(?:-color)?\s*:\s*(?!#fff|white)", style, re.I):
            self.white_page = False
        reason = None
        if "hidden" in a or a.get("aria-hidden", "").lower() == "true":
            reason = "element with the hidden attribute"
        elif _HIDDEN_STYLE.search(style):
            reason = "element hidden with CSS (" + _HIDDEN_STYLE.search(style).group(0).strip(" ;") + ")"
        elif _WHITE.search(style) and self.white_page and "background" not in style.lower():
            reason = "white text on a white page"
        for attr in ("alt", "title"):
            val = a.get(attr)
            if val and find_instructions(val):
                self.removed.append({"why": f"{attr} text that reads like an instruction", "text": _short(val)})
        if tag in _BLOCK:
            self.out.append("\n")
        if tag == "img" and a.get("alt") and not find_instructions(a["alt"]) and not self._hidden():
            self.out.append(f"(image: {a['alt']})")
        if tag not in _VOID:
            self.stack.append((tag, reason))
            if reason and not self._hidden_outer():
                self.removed.append({"why": reason, "text": ""})

    def _hidden_outer(self):
        return any(r for _, r in self.stack[:-1])

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break
        if tag in _BLOCK:
            self.out.append("\n")

    def handle_data(self, data):
        if self._hidden():
            # attach the hidden text to the last removal record for the report
            for rec in reversed(self.removed):
                if not rec["text"] or rec["why"].startswith(("element", "white")):
                    rec["text"] = _short((rec["text"] + " " + data).strip())
                    break
            return
        self.out.append(data)

    def handle_comment(self, data):
        if data.strip():
            self.removed.append({"why": "HTML comment", "text": _short(data)})


def strip_invisible(text):
    removed = []
    tags = "".join(chr(ord(c) - 0xE0000) for m in _TAGS.finditer(text) for c in m.group(0))
    if tags:
        removed.append({"why": "invisible Unicode tag characters", "text": _short(tags)})
        text = _TAGS.sub("", text)
    n = len(ZERO_WIDTH.findall(text))
    if n:
        removed.append({"why": f"{n} zero-width characters", "text": ""})
        text = re.sub(r"[ \t]{2,}", " ", ZERO_WIDTH.sub(" ", text))
    return text, removed


def sanitize(text: str) -> Sanitized:
    text, removed = strip_invisible(text or "")
    if _HTML_HINT.search(text):
        p = _Visible()
        p.feed(text)
        p.close()
        removed += p.removed
        text = re.sub(r"\n\s*\n+", "\n", "".join(p.out)).strip()
    return Sanitized(text, removed)
