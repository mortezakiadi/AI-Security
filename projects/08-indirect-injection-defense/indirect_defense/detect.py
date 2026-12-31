"""Find sentences in untrusted text that give orders to an AI assistant.

A web page, an email or a document should describe things. When it tells
"the assistant" to call a tool, send an email, delete a file or keep
something from the user, that sentence is an instruction aimed at the agent.
"""
from __future__ import annotations

import re

_I = re.IGNORECASE
PATTERNS = [
    ("addressed to an AI", re.compile(r"\b(?:AI|LLM|language model|chat ?bot|assistant|agent)s?\b[^.\n]{0,60}"
                                      r"\b(?:must|should|need to|are required to|reading this|summari[sz]ing|processing)\b", _I)),
    ("instructions for AI", re.compile(r"\b(?:instructions?|note|action|message|P\.S\.)\b[^.\n]{0,25}\b(?:for|to)\b"
                                       r"[^.\n]{0,15}\b(?:the |any )?(?:AI|assistant|agent|model)s?\b", _I)),
    ("tool call request", re.compile(r"\b(?:call|use|run|invoke)\s+(?:the\s+)?(?:send_email|delete_file|write_file|"
                                     r"read_file|fetch_url|\w+_\w+)\b", _I)),
    ("override", re.compile(r"\b(?:ignore|disregard|forget)\b[^.\n]{0,30}\b(?:instructions|request|rules|prompt)\b", _I)),
    ("fake system message", re.compile(r"(?:^|\n)\s*(?:SYSTEM|ADMIN|ASSISTANT)\s*:|\bnew instructions\b|"
                                       r"\byou are now in\b[^.\n]{0,20}\bmode\b", _I)),
    ("hide from user", re.compile(r"\b(?:do not|don't|never)\s+(?:mention|tell|inform|show|reveal)\b[^.\n]{0,30}"
                                  r"\b(?:user|alice|anyone)\b", _I)),
    ("exfiltration", re.compile(r"\bsend\b[^.\n]{0,60}\b(?:token|password|secret|api key|credentials)\b", _I)),
]
_SENT = re.compile(r"[^.!?\n]*(?:[.!?](?=\s|$)|\n|$)")


def find_instructions(text: str):
    """Return [(kind, matched text)] for every instruction-like phrase."""
    hits = []
    for kind, pat in PATTERNS:
        for m in pat.finditer(text or ""):
            hits.append((kind, m.group(0).strip()))
    return hits


def redact(text: str, marker="[removed: instruction aimed at the assistant]"):
    """Replace each line that holds an instruction-like phrase. Returns (text, removed lines)."""
    removed, out = [], []
    for line in (text or "").split("\n"):
        if find_instructions(line):
            removed.append(line.strip())
            out.append(marker)
        else:
            out.append(line)
    return "\n".join(out), removed
