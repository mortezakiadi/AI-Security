"""Access control list checks.

Each document lists the groups allowed to read it. 'everyone' means every
employee. A user may read a document when they share a group with it or own it.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

EVERYONE = "everyone"


@dataclass(frozen=True)
class User:
    name: str
    groups: tuple


def can_read(user: User, doc) -> bool:
    if EVERYONE in doc.groups:
        return True
    if user.name == doc.owner:
        return True
    return bool(set(user.groups) & set(doc.groups))


def why_not(user: User, doc) -> str:
    return (f"{user.name} is in {', '.join(user.groups) or 'no groups'}; "
            f"{doc.id} is for {', '.join(doc.groups)}")


def load_users(path) -> dict:
    raw = yaml.safe_load(Path(path).read_text()) or {}
    return {name: User(name, tuple(v.get("groups", ()))) for name, v in raw.items()}
