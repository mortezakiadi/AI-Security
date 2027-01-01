"""Parse squid's native access.log format.

One line per request:
  time.ms elapsed_ms client_ip action/status bytes method url ident hierarchy/peer content_type
For an HTTPS request the method is CONNECT and the url is host:port. The proxy
only sees the host name, because everything after that is encrypted.
"""
from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urlsplit


@dataclass(frozen=True)
class Entry:
    time: float
    elapsed_ms: int
    client: str
    action: str
    status: int
    bytes: int
    method: str
    host: str
    port: int
    url: str
    line: str


def parse_line(line: str):
    parts = line.split()
    if len(parts) < 7:
        return None
    try:
        t, elapsed, client, code, size, method, url = parts[:7]
        action, _, status = code.partition("/")
        if method == "CONNECT":
            host, _, port = url.rpartition(":")
            port = int(port or 443)
        else:
            u = urlsplit(url)
            host = u.hostname or ""
            port = u.port or (443 if u.scheme == "https" else 80)
        return Entry(float(t), int(elapsed), client, action, int(status or 0), int(size), method,
                     host.lower(), port, url, line.rstrip("\n"))
    except ValueError:
        return None


def parse(text: str) -> list:
    return [e for e in (parse_line(x) for x in text.splitlines() if x.strip()) if e]
