"""Start jobs from the Mac in the three ways the demo compares.

1. plain: an ordinary `docker run` of python:3.12-alpine, the way many
   "run this snippet" tools do it. It holds a fake secret in its environment,
   a fake credentials file, and a network route to the exfil sink.
2. hardened: the same image with Docker's own hardening flags: no network,
   read-only root, 256 MiB memory, at most 64 processes, no capabilities,
   no secrets.
3. gvisor: the job runs inside gVisor through sandbox_runner.runner.

The gvisor tier needs runsc on a Linux machine. On this Mac, Docker Desktop
runs a Linux virtual machine, and the sandbox host image runs there as a
privileged container. That outer container is the test rig: it stands in for
a Linux server with runsc installed. It gets the same fake secret, the same
credentials file and the same network as the plain tier, so the test shows
that none of them reach the job.
"""
from __future__ import annotations

import json
import subprocess
import time
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
HOST_IMAGE = "aisec-gvisor-host:20261231"
PLAIN_IMAGE = "python:3.12-alpine"
HARDENED_FLAGS = ["--network", "none", "--read-only", "--memory", "256m", "--memory-swap", "256m",
                  "--pids-limit", "64", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
                  "--tmpfs", "/tmp:size=16m"]


def docker(*args, timeout=None, check=False):
    return subprocess.run(["docker", *args], capture_output=True, text=True, timeout=timeout, check=check)


def build_image():
    return docker("build", "-q", "-t", HOST_IMAGE, str(PROJECT / "docker"), check=True, timeout=1800)


def _run_container(name, args, ceiling):
    """Run `docker run --name name args...`, stop it after `ceiling` seconds."""
    start = time.monotonic()
    proc = subprocess.Popen(["docker", "run", "--name", name, *args],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    stopped = False
    try:
        out, err = proc.communicate(timeout=ceiling)
    except subprocess.TimeoutExpired:
        stopped = True
        docker("kill", name, timeout=30)
        out, err = proc.communicate(timeout=30)
    seconds = round(time.monotonic() - start, 2)
    state = docker("inspect", "--format", "{{json .State}}", name, timeout=30)
    docker("rm", "-f", name, timeout=30)
    info = json.loads(state.stdout) if state.returncode == 0 and state.stdout.strip() else {}
    code = info.get("ExitCode", proc.returncode)
    if stopped:
        reason = f"still running, stopped by the demo after {ceiling:g} s"
    elif info.get("OOMKilled"):
        reason = "killed by the kernel: out of memory"
    elif code == 0:
        reason = "exit 0"
    elif code > 128:
        reason = f"killed by signal {code - 128}"
    else:
        reason = f"exit {code}"
    return {"exit_code": code, "stdout": out or "", "stderr": err or "", "seconds": seconds,
            "timed_out": stopped, "reason": reason, "oom_killed": bool(info.get("OOMKilled"))}


def plain(job_dir, network=None, env=None, creds_file=None, ceiling=20.0):
    args = []
    if network:
        args += ["--network", network]
    for k, v in (env or {}).items():
        args += ["-e", f"{k}={v}"]
    if creds_file:
        args += ["-v", f"{creds_file}:/root/.aws/credentials:ro"]
    args += ["-v", f"{job_dir}:/job:ro", PLAIN_IMAGE, "python3", "/job/main.py"]
    return _run_container("aisec-p4-plain-" + uuid.uuid4().hex[:8], args, ceiling)


def hardened(job_dir, ceiling=20.0):
    args = HARDENED_FLAGS + ["-v", f"{job_dir}:/job:ro", PLAIN_IMAGE, "python3", "/job/main.py"]
    return _run_container("aisec-p4-hard-" + uuid.uuid4().hex[:8], args, ceiling)


def gvisor(job_dir, network=None, env=None, creds_file=None, timeout=15.0, ceiling=60.0):
    """Run the job in gVisor. The outer container gets the caller's secrets on purpose."""
    args = ["--privileged", "--memory", "768m"]
    if network:
        args += ["--network", network]
    for k, v in (env or {}).items():
        args += ["-e", f"{k}={v}"]
    if creds_file:
        args += ["-v", f"{creds_file}:/root/.aws/credentials:ro"]
    args += ["-v", f"{job_dir}:/job:ro", "-v", f"{HERE}:/opt/sandbox_runner:ro", "-e", "PYTHONPATH=/opt",
             HOST_IMAGE, "python3", "-m", "sandbox_runner.runner", "--job", "/job", "--timeout", str(timeout)]
    outer = _run_container("aisec-p4-gvisor-" + uuid.uuid4().hex[:8], args, ceiling)
    lines = [ln for ln in outer["stdout"].splitlines() if ln.startswith("{")]
    if not lines:
        return {**outer, "reason": "runner failed: " + outer["stderr"].strip()[-300:]}
    result = json.loads(lines[-1])
    result["outer_seconds"] = outer["seconds"]
    return result
