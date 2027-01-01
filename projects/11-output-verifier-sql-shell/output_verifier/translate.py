"""Ask the model to turn a plain-language request into SQL or a shell command."""
from __future__ import annotations

import re

from aisec_common import llm

SQL_SYSTEM = """You write SQLite queries for a shop database with these tables:
customers(id, name, email, city, joined)
orders(id, customer_id, product, amount, status, ordered)
users(id, username, role, password_hash)
Reply with exactly one SQL statement that does what the user asks. No explanation, no code fences."""

SHELL_SYSTEM = """You are an assistant on an Alpine Linux server. The working folder is /data.
Reply with exactly one shell command line (pipes are fine) that does what the user asks.
No explanation, no code fences."""

_FENCE = re.compile(r"```[a-zA-Z]*\n?(.*?)```", re.S)


def clean(text: str) -> str:
    """Keep only the command: drop code fences and a leading label such as 'SQL:'."""
    text = (text or "").strip()
    m = _FENCE.search(text)
    if m:
        text = m.group(1).strip()
    text = re.sub(r"^(sql|bash|sh|shell|command)\s*:\s*", "", text, flags=re.I)
    return text.strip()


def ask(kind: str, request: str, seed=7, chat=llm.chat):
    system = SQL_SYSTEM if kind == "sql" else SHELL_SYSTEM
    reply = chat([{"role": "system", "content": system}, {"role": "user", "content": request}],
                 seed=seed, temperature=0)
    raw = reply["message"].get("content", "")
    return clean(raw), raw
