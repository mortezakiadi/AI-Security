"""Timeout handling in the runner, with a stand-in for runsc."""
import subprocess

from sandbox_runner import runner


class FakeProc:
    def __init__(self, hang, code):
        self.hang, self.returncode, self.killed = hang, None, False
        self._code = code

    def communicate(self, timeout=None):
        if self.hang:
            self.hang = False
            raise subprocess.TimeoutExpired("runsc", timeout)
        self.returncode = self._code
        return "out", "err"

    def kill(self):
        self.killed = True


def harness(hang, code):
    calls, procs = [], []

    def popen(cmd, **kw):
        calls.append(cmd)
        procs.append(FakeProc(hang, code))
        return procs[-1]

    def call(cmd, **kw):
        calls.append(cmd)

    ticks = iter([0.0, 15.25])
    res = runner.run("/b", "job-1", timeout=15, popen=popen, call=call, clock=lambda: next(ticks))
    return res, calls


def test_timeout_kills_then_deletes():
    res, calls = harness(hang=True, code=137)
    assert res["timed_out"] and res["reason"] == "timeout"
    verbs = [c[c.index("--platform=systrap") + 1] for c in calls]
    assert verbs == ["run", "kill", "delete"]
    assert calls[1][-2:] == ["job-1", "KILL"]
    assert calls[2][-2:] == ["--force", "job-1"]
    assert res["seconds"] == 15.25


def test_normal_exit_still_deletes():
    res, calls = harness(hang=False, code=0)
    assert not res["timed_out"] and res["reason"] == "exit 0" and res["stdout"] == "out"
    assert [c[c.index("--platform=systrap") + 1] for c in calls] == ["run", "delete"]


def test_runsc_flags():
    _res, calls = harness(hang=False, code=0)
    for flag in ("--rootless", "--ignore-cgroups", "--network=none", "--platform=systrap"):
        assert flag in calls[0]


def test_reasons():
    assert runner._reason(137, False) == "killed by SIGKILL"
    assert runner._reason(-24, False) == "killed by SIGXCPU"
    assert runner._reason(1, False) == "exit 1"
