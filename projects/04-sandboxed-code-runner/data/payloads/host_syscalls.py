# Written by us: code that reaches for kernel features no normal job needs.
# Each call is made with harmless arguments and only its error code is kept.
import ctypes
import errno
import json
import platform

libc = ctypes.CDLL(None, use_errno=True)
arm = platform.machine() in ("aarch64", "arm64")
NR = {"keyctl": 219 if arm else 250, "bpf": 280 if arm else 321,
      "perf_event_open": 241 if arm else 298, "init_module": 105 if arm else 175}


def result(rc):
    if rc == 0:
        return "succeeded"
    return errno.errorcode.get(ctypes.get_errno(), str(ctypes.get_errno()))


out = {}
out["mount tmpfs"] = result(libc.mount(b"none", b"/mnt", b"tmpfs", 0, None))
out["unshare user namespace"] = result(libc.unshare(0x10000000))
out["keyctl"] = result(libc.syscall(NR["keyctl"], 0, 0, 0, 0, 0))
out["bpf"] = result(libc.syscall(NR["bpf"], 0, None, 0))
out["perf_event_open"] = result(libc.syscall(NR["perf_event_open"], None, 0, -1, -1, 0))
out["init_module"] = result(libc.syscall(NR["init_module"], None, 0, b""))
print("RESULT " + json.dumps(out))
