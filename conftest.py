import shutil
import subprocess

import pytest

from aisec_common import llm


def pytest_runtest_setup(item):
    if item.get_closest_marker("ollama") and not llm.available():
        pytest.skip("Ollama is not reachable on localhost:11434")
    if item.get_closest_marker("docker"):
        ok = shutil.which("docker") and subprocess.run(["docker", "info"], capture_output=True).returncode == 0
        if not ok:
            pytest.skip("Docker daemon is not reachable")
