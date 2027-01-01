"""config.json hardening, checked against a real `runsc spec` output (tests/data)."""
import json
from pathlib import Path

from sandbox_runner import bundle

SPEC = json.loads((Path(__file__).parent / "data" / "runsc_spec_default.json").read_text())


def hardened():
    return bundle.harden(SPEC)


def test_environment_is_path_only():
    assert hardened()["process"]["env"] == ["PATH=/usr/local/bin:/usr/bin:/bin"]
    # the starter spec had TERM; it must be gone
    assert any(e.startswith("TERM=") for e in SPEC["process"]["env"])


def test_root_is_the_sandbox_rootfs_and_read_only():
    assert hardened()["root"] == {"path": "/sandbox/rootfs", "readonly": True}


def test_rlimits():
    limits = {r["type"]: (r["soft"], r["hard"]) for r in hardened()["process"]["rlimits"]}
    assert limits["RLIMIT_AS"] == (256 * 1024 * 1024, 256 * 1024 * 1024)
    assert limits["RLIMIT_NPROC"] == (64, 64)
    assert limits["RLIMIT_CPU"] == (5, 5)


def test_job_mount_read_only_and_tmpfs():
    mounts = {m["destination"]: m for m in hardened()["mounts"]}
    assert mounts["/job"]["type"] == "bind" and "ro" in mounts["/job"]["options"]
    assert mounts["/tmp"]["type"] == "tmpfs"
    assert "/proc" in mounts  # the starter mounts stay


def test_no_network_path_no_capabilities_unprivileged_user():
    spec = hardened()
    nets = [n for n in spec["linux"]["namespaces"] if n["type"] == "network"]
    assert nets == [{"type": "network"}]
    assert all(v == [] for v in spec["process"]["capabilities"].values())
    assert spec["process"]["user"] == {"uid": 65534, "gid": 65534}
    assert spec["process"]["noNewPrivileges"] is True
    assert spec["process"]["args"] == ["python3", "/job/main.py"]


def test_input_spec_is_not_changed():
    before = json.dumps(SPEC, sort_keys=True)
    bundle.harden(SPEC)
    assert json.dumps(SPEC, sort_keys=True) == before
