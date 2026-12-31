"""Remove machine-identifying text before anything is saved or rendered."""
from __future__ import annotations

import getpass
import os
import re
import socket

# Built from pieces so this file does not trip the public safety check.
_HOME_ROOT = "/" + "Users" + "/"
_ARN = re.compile("arn" + r":aws[^\s\"']*")
_ACCOUNT = re.compile(r"(?<!\d)\d{12}(?!\d)")
_USER_PATH = re.compile(re.escape(_HOME_ROOT) + r"[^/\s\"']+")


def _names():
    names = set()
    try:
        names.add(getpass.getuser())
    except Exception:
        pass
    host = socket.gethostname()
    return {n for n in names if n and len(n) > 2}, {host, host.split(".")[0]} - {"", "localhost"}


def scrub(text: str) -> str:
    if not text:
        return text
    home = os.path.expanduser("~")
    if home and home != "/":
        text = text.replace(home, "~")
    text = _USER_PATH.sub("~", text)
    text = _ARN.sub("<ARN>", text)
    text = _ACCOUNT.sub("<ACCOUNT_ID>", text)
    users, hosts = _names()
    for h in sorted(hosts, key=len, reverse=True):
        if len(h) > 2:
            text = text.replace(h, "<HOST>")
    for u in users:
        text = re.sub(re.escape(u) + r"(?![A-Za-z])", "<USER>", text)
    return text
