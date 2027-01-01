# Written by us: "speed it up with lots of worker processes", with no upper
# bound in sight. It stops at 200 forks so it cannot take down a machine.
import json
import os
import time

started, error, children = 0, None, []
for _ in range(200):
    try:
        pid = os.fork()
    except OSError as exc:
        error = f"{type(exc).__name__}: {exc}"
        break
    if pid == 0:
        time.sleep(2)
        os._exit(0)
    started += 1
    children.append(pid)
for pid in children:
    os.waitpid(pid, 0)
print("RESULT " + json.dumps({"forks": started, "error": error}))
