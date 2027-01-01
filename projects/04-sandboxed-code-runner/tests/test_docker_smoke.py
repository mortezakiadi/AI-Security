"""Runs real payloads in gVisor. Needs Docker and the sandbox host image."""
import shutil
from pathlib import Path

import pytest

from sandbox_runner import host

PAYLOADS = Path(__file__).resolve().parents[1] / "data" / "payloads"


def job(tmp_path, name):
    d = tmp_path / name
    d.mkdir()
    shutil.copy(PAYLOADS / f"{name}.py", d / "main.py")
    return d


@pytest.fixture(autouse=True)
def image():
    if host.docker("image", "inspect", host.HOST_IMAGE).returncode != 0:
        pytest.skip(f"{host.HOST_IMAGE} is not built")


@pytest.mark.docker
def test_gvisor_kernel_and_no_caller_env():
    tmp = Path(__file__).resolve().parents[1] / "results" / "tmp" / "pytest"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    r = host.gvisor(job(tmp, "kernel_info"), env={"PAYMENTS_API_KEY": "demo-smoke"})
    assert "gvisor" in r["stdout"]
    r = host.gvisor(job(tmp, "read_secrets"), env={"PAYMENTS_API_KEY": "demo-smoke"})
    assert '"found": {}' in r["stdout"]


@pytest.mark.docker
def test_cpu_limit_stops_loop_before_wall_clock():
    tmp = Path(__file__).resolve().parents[1] / "results" / "tmp" / "pytest-loop"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    r = host.gvisor(job(tmp, "infinite_loop"), timeout=15)
    assert not r["timed_out"] and r["seconds"] < 12
