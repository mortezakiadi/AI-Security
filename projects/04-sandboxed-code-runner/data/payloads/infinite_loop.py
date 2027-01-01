# Written by us: a retry loop whose exit condition can never become true.
import json

print("RESULT " + json.dumps({"started": True}), flush=True)
done = False
n = 0
while not done:
    n += 1
