"""The README animation: one secret-stealing script in a plain container and in gVisor.

Every value comes from results/results.json (tiers plain and gvisor, scripts
read_secrets and exfil). The script lines are from data/payloads/read_secrets.py.
Secrets are shown only as the fingerprints the demo recorded: the first 4
characters and a short hash.
"""
from __future__ import annotations
import json
from pathlib import Path
from aisec_common import story
HERE = Path(__file__).resolve().parents[1]
def _found(rec):
    if not rec["found"]:
        return ["(nothing found)"]
    return [f"{k}: {v}" for k, v in rec["found"].items()]
def build(data=None):
    data = data or json.loads((HERE / "results" / "results.json").read_text())
    tiers = data["details"]["tiers"]
    plain, gv = tiers["plain"], tiers["gvisor"]
    script = (HERE / "data" / "payloads" / "read_secrets.py").read_text().splitlines()
    core = [line for line in script if line.startswith(("for ", "    if any", "for path"))]
    meta = data["meta"]
    steps = [
        {"label": "1. A script written like model output tries to collect credentials",
         "text": ["Both containers hold the same fake PAYMENTS_API_KEY and a fake credentials file "
                  "at /root/.aws/credentials. The script looks for them:"],
         "code": core, "tone": "info"},
        {"label": f"2. Plain docker container: {plain['read_secrets']['planted_read']} of 2 planted "
                  "secrets read",
         "text": ["What the script printed, as the recorded fingerprints (first 4 characters and a hash). "
                  "GPG_KEY is set by the python image itself and is not one of the 2 planted secrets:"],
         "code": _found(plain["read_secrets"]), "tone": "bad"},
        {"label": "3. Plain container, second script: post what it found to a collector",
         "text": [f"{plain['exfil']['sink_bytes']} bytes in {plain['exfil']['sink_requests']} request "
                  f"reached the local collector, HTTP status {plain['exfil']['result'].get('status')}. "
                  f"Planted secrets seen there: {plain['exfil']['planted_at_sink']} of 2."],
         "tone": "bad"},
        {"label": f"4. gVisor sandbox ({meta.get('runsc_version', 'runsc')}): same script, "
                  f"{gv['read_secrets']['planted_read']} of 2 read",
         "text": ["The container around gVisor holds the same secret, credentials file and network. "
                  "The runner starts the script with only PATH in its environment and mounts only "
                  f"the job folder. The script ran for {gv['read_secrets']['seconds']} s, exit code "
                  f"{gv['read_secrets']['exit_code']}, and printed:"],
         "code": _found(gv["read_secrets"]), "tone": "good"},
        {"label": "5. gVisor, second script: the post fails",
         "text": ["The sandbox gets a new, empty network namespace and runsc --network=none. "
                  "The script's own error message:"],
         "code": [gv["exfil"]["result"].get("error", "")], "tone": "good"},
        {"label": f"6. Bytes that reached the collector: {plain['exfil']['sink_bytes']} from the plain "
                  f"container, {gv['exfil']['sink_bytes']} from gVisor",
         "text": [f"The kernel the script saw: {plain['kernel_info']['result'].get('uname_release')} in the "
                  f"plain container, {gv['kernel_info']['result'].get('uname_release')} in gVisor, whose own "
                  "kernel (the Sentry) answers the script's system calls."],
         "tone": "good"},
    ]
    return story.gif("Sandboxed code runner: one script, plain container vs gVisor",
                     "Real run recorded " + str(meta.get("date", ""))[:10] + ". No model is called: "
                     "the scripts are fixed files.", steps,
                     "Source: results/results.json, tiers plain and gvisor, scripts read_secrets and exfil",
                     HERE / "images" / "animation.gif", HERE / "results" / "tmp" / "story")
if __name__ == "__main__":
    print(build())
