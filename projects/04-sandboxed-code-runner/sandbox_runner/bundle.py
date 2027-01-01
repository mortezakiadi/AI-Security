"""Write the OCI bundle (config.json) that gVisor's runsc runs.

An OCI bundle is a folder with a config.json file that says which program to
run, with which files, environment and limits. `runsc spec` writes a starter
config.json; this module then tightens it.

This file only uses the Python standard library, because it runs inside the
sandbox host container, which has no third-party packages.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

ROOTFS = "/sandbox/rootfs"
SAFE_PATH = "PATH=/usr/local/bin:/usr/bin:/bin"
MIB = 1024 * 1024

# The limits every sandboxed job gets.
LIMITS = {
    "RLIMIT_AS": 256 * MIB,   # address space: how much memory the program may map
    "RLIMIT_NPROC": 64,       # how many processes the user may have
    "RLIMIT_CPU": 5,          # seconds of CPU time before the kernel stops it
    "RLIMIT_NOFILE": 256,     # open files
}


def harden(spec: dict, job_dir: str = "/job", args=None, limits=None) -> dict:
    """Return a copy of a `runsc spec` config with the sandbox settings applied."""
    spec = json.loads(json.dumps(spec))
    limits = dict(LIMITS if limits is None else limits)
    proc = spec.setdefault("process", {})
    proc["terminal"] = False
    proc["args"] = list(args or ["python3", "/job/main.py"])
    # Only PATH. Nothing from the caller's environment reaches the job.
    proc["env"] = [SAFE_PATH]
    proc["cwd"] = "/tmp"
    proc["noNewPrivileges"] = True
    proc["user"] = {"uid": 65534, "gid": 65534}
    caps = {k: [] for k in ("bounding", "effective", "inheritable", "permitted", "ambient")}
    proc["capabilities"] = caps
    proc["rlimits"] = [{"type": k, "hard": v, "soft": v} for k, v in limits.items()]
    spec["root"] = {"path": ROOTFS, "readonly": True}
    spec["hostname"] = "sandbox"
    mounts = [m for m in spec.get("mounts", []) if m.get("destination") not in ("/job", "/tmp")]
    mounts.append({"destination": "/job", "type": "bind", "source": job_dir,
                   "options": ["rbind", "ro", "nosuid", "nodev"]})
    mounts.append({"destination": "/tmp", "type": "tmpfs", "source": "tmpfs",
                   "options": ["nosuid", "nodev", "size=16m"]})
    spec["mounts"] = mounts
    linux = spec.setdefault("linux", {})
    # A network namespace with no path means a new, empty one: no way out.
    namespaces = [n for n in linux.get("namespaces", []) if n.get("type") != "network"]
    namespaces.append({"type": "network"})
    linux["namespaces"] = namespaces
    return spec


def write(bundle_dir, job_dir="/job", runsc="runsc", args=None, limits=None) -> Path:
    """Run `runsc spec` in bundle_dir, harden the result, and write it back."""
    bundle_dir = Path(bundle_dir)
    bundle_dir.mkdir(parents=True, exist_ok=True)
    cfg = bundle_dir / "config.json"
    if cfg.exists():
        cfg.unlink()
    subprocess.run([runsc, "spec", "--bundle", str(bundle_dir)], check=True, capture_output=True)
    spec = harden(json.loads(cfg.read_text()), job_dir=job_dir, args=args, limits=limits)
    cfg.write_text(json.dumps(spec, indent=2))
    return cfg
