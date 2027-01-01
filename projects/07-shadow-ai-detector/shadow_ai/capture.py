"""Produce a real squid access.log from Docker containers.

A squid proxy and one python:3.12-alpine container per machine run on a private
Docker network. Each machine container sends its requests through the proxy,
and squid writes one line per request to a mounted folder. The containers and
the network are removed afterwards, even when something fails.
"""
from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
NETWORK = "aisec-p7-net"
SUBNET = "172.31.77.0/24"
PROXY_IP = "172.31.77.2"
SQUID_IMAGE = "ubuntu/squid"
CLIENT_IMAGE = "python:3.12-alpine"
PREFIX = "aisec-p7-"


def _docker(*args, check=True, **kw):
    return subprocess.run(["docker", *args], capture_output=True, text=True, check=check, **kw)


def cleanup(names=()):
    for name in [PREFIX + "squid", *[PREFIX + n for n in names]]:
        _docker("rm", "-f", name, check=False)
    _docker("network", "rm", NETWORK, check=False)


def _wait_ready(log_dir: Path, timeout=60):
    deadline = time.time() + timeout
    cache_log = log_dir / "cache.log"
    while time.time() < deadline:
        if cache_log.exists() and "Accepting HTTP Socket connections" in cache_log.read_text(errors="replace"):
            return True
        time.sleep(0.5)
    raise RuntimeError("squid did not start within %s seconds" % timeout)


def run(clients: dict, log_dir, conf=HERE / "docker" / "squid.conf", script=HERE / "docker" / "client.py"):
    """clients: {name: {"ip": ..., "requests": [[url, times], ...]}}.

    Returns (access_log_text, {name: [client result dicts]}).
    """
    log_dir = Path(log_dir)
    log_dir.mkdir(parents=True, exist_ok=True)
    for old in log_dir.glob("*.log"):
        old.unlink()
    log_dir.chmod(0o777)
    cleanup(clients)
    proxy = f"http://{PROXY_IP}:3128"
    try:
        _docker("network", "create", "--subnet", SUBNET, NETWORK)
        _docker("run", "-d", "--rm", "--name", PREFIX + "squid", "--network", NETWORK, "--ip", PROXY_IP,
                "-v", f"{Path(conf).resolve()}:/etc/squid/squid.conf:ro", "-v", f"{log_dir.resolve()}:/var/log/squid",
                SQUID_IMAGE)
        _wait_ready(log_dir)
        procs = {}
        for name, c in clients.items():
            procs[name] = subprocess.Popen(
                ["docker", "run", "--rm", "--name", PREFIX + name, "--hostname", name, "--network", NETWORK,
                 "--ip", c["ip"], "-e", f"HTTPS_PROXY={proxy}", "-e", f"HTTP_PROXY={proxy}",
                 "-e", "PLAN=" + json.dumps(c["requests"]), "-v", f"{Path(script).resolve()}:/client.py:ro",
                 CLIENT_IMAGE, "python", "/client.py"],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        replies = {}
        for name, p in procs.items():
            out, err = p.communicate(timeout=600)
            replies[name] = [json.loads(x) for x in out.splitlines() if x.startswith("{")]
            if p.returncode != 0:
                raise RuntimeError(f"client {name} failed: {err[-400:]}")
        time.sleep(1)
        _docker("stop", "-t", "10", PREFIX + "squid", check=False)  # squid flushes its log on shutdown
        text = (log_dir / "access.log").read_text(errors="replace")
        return text, replies
    finally:
        cleanup(clients)
