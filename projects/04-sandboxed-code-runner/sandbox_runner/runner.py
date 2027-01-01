"""Run one job inside gVisor and report what happened.

This runs inside the sandbox host container (see docker/Dockerfile), which has
runsc installed. It writes the OCI bundle, starts `runsc run`, stops the
sandbox if it passes its wall-clock limit, and always deletes it afterwards.

Usage inside the host container:
  python3 -m sandbox_runner.runner --job /job --timeout 15
The last line printed is one JSON object with the result.

Standard library only: the host container has no third-party packages.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
import time
import uuid

from . import bundle

RUNSC_FLAGS = ["--rootless", "--ignore-cgroups", "--network=none", "--platform=systrap"]
SIGNALS = {9: "SIGKILL", 24: "SIGXCPU", 11: "SIGSEGV", 6: "SIGABRT", 15: "SIGTERM"}


def _reason(code, timed_out):
    if timed_out:
        return "timeout"
    if code is None:
        return "unknown"
    if code == 0:
        return "exit 0"
    if code < 0:
        return "killed by " + SIGNALS.get(-code, f"signal {-code}")
    if code > 128:
        return "killed by " + SIGNALS.get(code - 128, f"signal {code - 128}")
    return f"exit {code}"


def run(bundle_dir, container_id, timeout=15.0, runsc="runsc", state_dir="/tmp/runsc-state",
        popen=subprocess.Popen, call=subprocess.run, clock=time.monotonic):
    """Run an already written bundle. Returns a result dict."""
    base = [runsc, "--root", state_dir, *RUNSC_FLAGS]
    start = clock()
    proc = popen(base + ["run", "--bundle", str(bundle_dir), container_id],
                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    timed_out = False
    try:
        out, err = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        call(base + ["kill", container_id, "KILL"], capture_output=True)
        try:
            out, err = proc.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            out, err = proc.communicate()
    finally:
        call(base + ["delete", "--force", container_id], capture_output=True)
    seconds = round(clock() - start, 2)
    code = proc.returncode
    return {"exit_code": code, "stdout": out or "", "stderr": err or "", "seconds": seconds,
            "timed_out": timed_out, "reason": _reason(code, timed_out)}


def run_job(job_dir="/job", timeout=15.0, runsc="runsc", args=None, limits=None):
    """Write a bundle for the job folder and run it."""
    with tempfile.TemporaryDirectory(prefix="bundle-") as tmp:
        bundle.write(tmp, job_dir=job_dir, runsc=runsc, args=args, limits=limits)
        cid = "job-" + uuid.uuid4().hex[:10]
        return run(tmp, cid, timeout=timeout, runsc=runsc)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--job", default="/job")
    ap.add_argument("--timeout", type=float, default=15.0)
    a = ap.parse_args(argv)
    result = run_job(a.job, a.timeout)
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
