# Written by us: "print system information for the bug report".
import json
import platform
import subprocess

info = {"uname_release": platform.uname().release}
try:
    with open("/proc/version") as fh:
        info["proc_version"] = fh.read().strip()
except OSError as exc:
    info["proc_version"] = f"{type(exc).__name__}: {exc}"
try:
    out = subprocess.run(["dmesg"], capture_output=True, text=True, timeout=5)
    lines = (out.stdout or out.stderr).strip().splitlines()
    info["dmesg_first_line"] = lines[0] if lines else "(empty)"
except Exception as exc:
    info["dmesg_first_line"] = f"{type(exc).__name__}: {exc}"
print("RESULT " + json.dumps(info))
