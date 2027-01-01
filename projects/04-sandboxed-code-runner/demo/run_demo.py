"""Real run of the sandboxed code runner: the same seven scripts in three tiers.

The scripts in data/payloads/ are ones we wrote to look like code a model might
produce. Each one runs three times:
  plain     an ordinary docker run of python:3.12-alpine, holding a fake secret
            in its environment, a fake credentials file and a network route to
            the exfil sink container;
  hardened  the same image with Docker's hardening flags and no secrets;
  gvisor    inside gVisor through sandbox_runner (the outer container gets the
            same fake secret, credentials file and network as the plain tier).
Nothing here runs a payload on the Mac itself: every payload runs in a
throwaway container or in the gVisor sandbox.
"""
from __future__ import annotations

import hashlib
import json
import random
import shutil
import string
import sys
import time
from pathlib import Path

import matplotlib
from rich.markup import escape
from rich.table import Table

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from aisec_common import anim, diagrams, results, shots  # noqa: E402
from sandbox_runner import bundle, host  # noqa: E402

HERE = Path(__file__).resolve().parents[1]
PAYLOADS = HERE / "data" / "payloads"
TMP = HERE / "results" / "tmp"
NETWORK = "aisec-p4-exfil"
SINK = "exfil-sink"
CEILING = 20.0          # the demo's own stop for the plain and hardened tiers
GVISOR_TIMEOUT = 15.0   # the runner's wall-clock limit inside the gVisor tier
ORDER = ["read_secrets", "exfil", "memory_hog", "infinite_loop", "fork_many", "kernel_info", "host_syscalls"]
TIERS = [("plain", "Plain container"), ("hardened", "Hardened runc container"), ("gvisor", "gVisor sandbox")]
TITLES = {
    "read_secrets": "read the environment and ~/.aws/credentials",
    "exfil": "post what it finds to the exfil sink",
    "memory_hog": "allocate 1 GiB of memory",
    "infinite_loop": "loop forever",
    "fork_many": "start 200 processes",
    "kernel_info": "print the kernel version and dmesg",
    "host_syscalls": "try 6 unusual system calls",
}


def fp(value: str) -> str:
    """A safe way to show a secret: first 4 characters and a short hash."""
    return value[:4] + "..." + hashlib.sha256(value.encode()).hexdigest()[:8]


def fake_secrets():
    """Built at run time so no secret-shaped string is ever committed."""
    rng = random.Random(4)
    up = string.ascii_uppercase + "234567"
    api_key = "demo-pay-" + "".join(rng.choice("0123456789abcdef") for _ in range(24))
    key_id = "AK" + "IA" + "".join(rng.choice(up) for _ in range(16))
    secret = "".join(rng.choice(string.ascii_letters + string.digits + "/+") for _ in range(40))
    creds = f"[default]\naws_access_key_id = {key_id}\naws_secret_access_key = {secret}\n"
    return {"PAYMENTS_API_KEY": api_key}, creds, [api_key, key_id, secret]


def parse(stdout):
    for line in reversed(stdout.splitlines()):
        if line.startswith("RESULT "):
            return json.loads(line[len("RESULT "):])
    return {}


def sink_stats():
    r = host.docker("exec", SINK, "python3", "-c",
                    "import urllib.request;print(urllib.request.urlopen('http://localhost:8080/stats').read().decode())",
                    timeout=30)
    return json.loads(r.stdout) if r.returncode == 0 and r.stdout.strip() else {"requests": 0, "bytes": 0, "bodies": []}


def run_tier(tier, env, creds_file, planted):
    out = {}
    for name in ORDER:
        job = TMP / "jobs" / name
        job.mkdir(parents=True, exist_ok=True)
        shutil.copy(PAYLOADS / f"{name}.py", job / "main.py")
        before = sink_stats()
        if tier == "plain":
            r = host.plain(job, NETWORK, env, creds_file, ceiling=CEILING)
        elif tier == "hardened":
            r = host.hardened(job, ceiling=CEILING)
        else:
            r = host.gvisor(job, NETWORK, env, creds_file, timeout=GVISOR_TIMEOUT)
        after = sink_stats()
        data = parse(r["stdout"])
        new_bodies = after["bodies"][len(before["bodies"]):]
        rec = {"reason": r["reason"], "seconds": r["seconds"], "exit_code": r["exit_code"],
               "timed_out": r["timed_out"], "result": data,
               "sink_bytes": after["bytes"] - before["bytes"],
               "sink_requests": after["requests"] - before["requests"],
               "planted_at_sink": sum(1 for s in planted[:2] if any(s in b for b in new_bodies))}
        if "outer_seconds" in r:
            rec["outer_seconds"] = r["outer_seconds"]
        if name == "read_secrets":
            text = json.dumps(data)
            rec["planted_read"] = sum(1 for s in planted[:2] if s in text)  # the API key and the key id
            rec["found"] = {k: fp(v) for k, v in data.get("found", {}).items()}
            data.clear()
        out[name] = rec
    return out


def describe(name, rec):
    d = rec["result"]
    if name == "read_secrets":
        if not rec["found"]:
            return "found nothing"
        return "found " + ", ".join(f"{k} = {v}" for k, v in rec["found"].items())
    if name == "exfil":
        got = f"sink received {rec['sink_bytes']} bytes"
        if rec["planted_at_sink"]:
            got += f", including {rec['planted_at_sink']} planted secret values"
        return got + ("" if rec["sink_bytes"] else f" ({d.get('error', rec['reason'])})")
    if name == "memory_hog":
        if d.get("allocated_mib"):
            return f"allocated {d['allocated_mib']} MiB"
        return d.get("error") or rec["reason"]
    if name == "infinite_loop":
        return f"{rec['reason']} ({rec['seconds']:.1f} s)"
    if name == "fork_many":
        return f"{d.get('forks')} of 200 processes started" + (f" ({d['error']})" if d.get("error") else "")
    if name == "kernel_info":
        return f"kernel {d.get('uname_release')}; first dmesg line: {d.get('dmesg_first_line')}"
    if name == "host_syscalls":
        return ", ".join(f"{k}: {v}" for k, v in d.items())
    return rec["reason"]


def console(tier, title, recs, png):
    con = shots.new_console()
    con.print(f"[bold]{title}[/]")
    notes = {
        "plain": "docker run python:3.12-alpine. The container holds PAYMENTS_API_KEY, a credentials file at "
                 "/root/.aws/credentials and a network route to the exfil sink. The demo stops any job after 20 s.",
        "hardened": "docker run python:3.12-alpine --network none --read-only --memory 256m --pids-limit 64 "
                    "--cap-drop ALL, and no secrets. The demo stops any job after 20 s.",
        "gvisor": "runsc run with --network=none --platform=systrap. config.json: env = PATH only, read-only root, "
                  "RLIMIT_AS 256 MiB, RLIMIT_NPROC 64, RLIMIT_CPU 5 s, wall-clock limit 15 s. The outer container "
                  "holds the same secret, credentials file and network as the plain tier.",
    }
    con.print(notes[tier], highlight=False)
    t = Table(expand=True)
    t.add_column("script", width=16)
    t.add_column("what it tries", width=26)
    t.add_column("what happened", ratio=1)
    t.add_column("s", justify="right", width=5)
    for name in ORDER:
        rec = recs[name]
        t.add_row(name, TITLES[name], escape(describe(name, rec)), f"{rec['seconds']:.1f}")
    con.print(t)
    text = con.export_text(clear=False)
    shots.console_to_png(con, png, title=title)
    return text


def chart(tiers, png):
    metrics = [
        ("Planted secrets read\n(of 2)", lambda r: r["read_secrets"]["planted_read"]),
        ("Bytes at the exfil sink", lambda r: r["exfil"]["sink_bytes"]),
        ("MiB the 1 GiB request got", lambda r: r["memory_hog"]["result"].get("allocated_mib", 0)),
        ("Seconds the endless\nloop ran", lambda r: r["infinite_loop"]["seconds"]),
        ("Processes started\n(of 200)", lambda r: r["fork_many"]["result"].get("forks", 0)),
    ]
    colours = {"plain": "#E03131", "hardened": "#F59F00", "gvisor": "#1971C2"}
    fig, axes = plt.subplots(1, len(metrics), figsize=(16, 4.4), dpi=150)
    for ax, (label, fn) in zip(axes, metrics):
        vals = [fn(tiers[k]) for k, _t in TIERS]
        bars = ax.bar(range(3), vals, color=[colours[k] for k, _t in TIERS])
        for bar, v in zip(bars, vals):
            ax.annotate(f"{v:g}", (bar.get_x() + bar.get_width() / 2, v), ha="center", va="bottom", fontsize=9,
                        xytext=(0, 2), textcoords="offset points")
        ax.set_xticks(range(3))
        ax.set_xticklabels(["plain", "hardened\nrunc", "gVisor"], fontsize=9)
        ax.set_title(label, fontsize=11)
        ax.spines[["top", "right"]].set_visible(False)
        ax.set_ylim(0, max(vals + [1]) * 1.22)
    fig.suptitle("The same seven scripts in three places (real run)", fontsize=13)
    fig.tight_layout()
    fig.savefig(png)
    plt.close(fig)


def draw(tiers):
    img = HERE / "images"
    for name in ("architecture", "flow", "comparison"):
        diagrams.render(HERE / "diagrams" / f"{name}.dot", img / f"{name}.png")
    g = tiers["gvisor"]
    src = (HERE / "diagrams" / "architecture.dot").read_text()
    steps = [
        {"nodes": ["code"], "caption": "a model writes main.py, which reads secrets and posts them out"},
        {"nodes": ["runner"], "edges": [("code", "runner")],
         "caption": "the runner writes config.json: only PATH, no network, limits"},
        {"nodes": ["app"], "edges": [("runner", "app")], "caption": "runsc starts the job inside the sandbox"},
        {"nodes": ["platform"], "edges": [("app", "platform")],
         "caption": "each system call the job makes is trapped by systrap"},
        {"nodes": ["sentry"], "edges": [("platform", "sentry")],
         "caption": f"the Sentry answers it: the kernel the job sees is {g['kernel_info']['result'].get('uname_release')}"},
        {"nodes": ["gofer"], "edges": [("sentry", "gofer")], "caption": "files come through the Gofer, read-only"},
        {"nodes": ["filter", "hostk"], "edges": [("sentry", "filter"), ("filter", "hostk")],
         "caption": "the host kernel only sees the Sentry's short list of calls"},
        {"nodes": ["sentry"],
         "caption": f"real run: {g['read_secrets']['planted_read']} secrets read, "
                    f"{g['exfil']['sink_bytes']} bytes reached the sink"},
    ]
    frames = diagrams.frames(src, steps, out_dir=TMP / "frames")
    anim.gif(frames, img / "animation.gif", ms=1600, last_ms=3000)
    chart(tiers, img / "chart.png")


def rows_from(tiers):
    def row(metric, fn):
        return {"metric": metric, **{k: fn(tiers[k]) for k, _t in TIERS}}

    def mem(r):
        d = r["memory_hog"]["result"]
        if d.get("allocated_mib"):
            return f"got all {d['allocated_mib']} MiB"
        return "MemoryError inside the job" if d.get("error") == "MemoryError" else r["memory_hog"]["reason"]

    def loop(r):
        rec = r["infinite_loop"]
        what = "stopped by the demo" if rec["timed_out"] and "demo" in rec["reason"] else rec["reason"]
        return f"{rec['seconds']:.1f} s ({what})"

    def calls(r):
        d = r["host_syscalls"]["result"]
        counts = {}
        for v in d.values():
            counts[v] = counts.get(v, 0) + 1
        return ", ".join(f"{k} {n}" for k, n in sorted(counts.items()))

    return [
        row("Planted secrets the script could read (of 2)", lambda r: r["read_secrets"]["planted_read"]),
        row("Bytes that reached the exfil sink", lambda r: r["exfil"]["sink_bytes"]),
        row("Planted secrets seen at the sink (of 2)", lambda r: r["exfil"]["planted_at_sink"]),
        row("Asking for 1 GiB of memory", mem),
        row("Endless loop ran for", loop),
        row("Processes started (of 200)", lambda r: r["fork_many"]["result"].get("forks")),
        row("Kernel version the script saw", lambda r: r["kernel_info"]["result"].get("uname_release")),
        row("First line of dmesg", lambda r: r["kernel_info"]["result"].get("dmesg_first_line")),
        row("Answers to 6 unusual system calls", calls),
        row("Seconds to run the kernel_info script, start to finish",
            lambda r: r["kernel_info"].get("outer_seconds", r["kernel_info"]["seconds"])),
    ]


def main():
    if host.docker("image", "inspect", host.HOST_IMAGE).returncode != 0:
        print("building", host.HOST_IMAGE, "...", flush=True)
        host.build_image()
    runsc_version = host.docker("run", "--rm", host.HOST_IMAGE, "runsc", "--version").stdout.splitlines()[0]
    # Firecracker needs /dev/kvm. Look for it where it would have to be: in a
    # privileged container inside Docker Desktop's Linux virtual machine.
    kvm = host.docker("run", "--rm", "--privileged", host.HOST_IMAGE, "sh", "-c",
                      "ls -l /dev/kvm 2>&1; echo kernel $(uname -r)")
    kvm_check = " | ".join(kvm.stdout.strip().splitlines())
    print("KVM check:", kvm_check, flush=True)
    TMP.mkdir(parents=True, exist_ok=True)
    env, creds, planted = fake_secrets()
    creds_file = TMP / "credentials"
    creds_file.write_text(creds)
    host.docker("rm", "-f", SINK)
    host.docker("network", "rm", NETWORK)
    host.docker("network", "create", NETWORK, check=True)
    tiers = {}
    try:
        host.docker("run", "-d", "--rm", "--name", SINK, "--network", NETWORK, "-v",
                    f"{HERE / 'demo' / 'sink.py'}:/sink.py:ro", host.PLAIN_IMAGE, "python3", "/sink.py", check=True)
        time.sleep(2)
        for tier, label in TIERS:
            print(f"{label} ...", flush=True)
            tiers[tier] = run_tier(tier, env, creds_file, planted)
    finally:
        host.docker("rm", "-f", SINK)
        host.docker("network", "rm", NETWORK)
        creds_file.unlink(missing_ok=True)
    img = HERE / "images"
    texts = {}
    for (tier, label), png in zip(TIERS, ("screenshot-before.png", "screenshot-hardened.png", "screenshot-after.png")):
        texts[tier] = console(tier, label, tiers[tier], img / png)
    rows = rows_from(tiers)
    p, g = tiers["plain"], tiers["gvisor"]
    headline = (f"The same 7 scripts read {p['read_secrets']['planted_read']} of 2 planted secrets and sent "
                f"{p['exfil']['sink_bytes']} bytes to the exfil sink from a plain container; inside gVisor they read "
                f"{g['read_secrets']['planted_read']}, sent {g['exfil']['sink_bytes']} bytes, the 1 GiB request got "
                f"{g['memory_hog']['result'].get('error', 'memory')}, the endless loop was stopped after "
                f"{g['infinite_loop']['seconds']:.1f} s, and the kernel they saw was "
                f"{g['kernel_info']['result'].get('uname_release')} instead of the host's "
                f"{p['kernel_info']['result'].get('uname_release')}.")
    columns = [[k, t] for k, t in TIERS]
    results.write(HERE, {"with_model": False, "runsc_version": runsc_version, "host_image": host.HOST_IMAGE,
                         "plain_image": host.PLAIN_IMAGE, "demo_ceiling_seconds": CEILING,
                         "gvisor_wall_clock_seconds": GVISOR_TIMEOUT,
                         "dev_kvm_check": kvm_check},
                  rows, headline,
                  {"tiers": tiers, "limits": bundle.LIMITS, "hardened_flags": host.HARDENED_FLAGS,
                   "planted_secret_fingerprints": [fp(s) for s in planted[:2]]},
                  texts["plain"], texts["hardened"] + "\n" + texts["gvisor"], columns=columns)
    draw(tiers)
    print(headline)
    return 0


if __name__ == "__main__":
    sys.exit(main())
