"""The interactive diagram page: the scripts read_secrets and exfil in a plain container and in gVisor.
It follows the same case as demo/animation.py and reads the same records: every value comes
from results/results.json (tiers plain and gvisor), and the script lines from
data/payloads/read_secrets.py. Secrets appear only as the fingerprints the demo recorded.
scripts/build_pages.py turns the returned dict into docs/04-sandboxed-code-runner/index.html.
"""
from __future__ import annotations
import json
from pathlib import Path
HERE = Path(__file__).resolve().parents[1]
def _found(rec):
    if not rec["found"]:
        return ["(nothing found)"]
    return [f"{k}: {v}" for k, v in rec["found"].items()]
def page(data=None):
    data = data or json.loads((HERE / "results" / "results.json").read_text())
    tiers = data["details"]["tiers"]
    plain, gv = tiers["plain"], tiers["gvisor"]
    script = (HERE / "data" / "payloads" / "read_secrets.py").read_text().splitlines()
    core = [line for line in script if line.startswith(("for ", "    if any", "for path"))]
    meta = data["meta"]
    src = "results/results.json → details.tiers"
    steps = [
        {"icon": "code", "tone": "info",
         "caption": "A script written like model output tries to collect credentials",
         "text": ["A model is a program that writes text, and it can write computer code too. Running that "
                  "code is risky, because nobody has checked what it does.",
                  "A container is a closed-off space on a computer where a program runs with its own files. "
                  "A secret is a value such as a password or a key that only the owner should see.",
                  "Both containers in this test hold the same fake PAYMENTS_API_KEY and a fake credentials file "
                  "at /root/.aws/credentials. We wrote this script to look for them, the way careless model "
                  "output might:"],
         "code": core, "source": "data/payloads/read_secrets.py"},
        {"icon": "box", "tone": "bad",
         "caption": f"Plain Docker container: {plain['read_secrets']['planted_read']} of 2 planted secrets read",
         "text": ["The kernel is the core of the operating system. It runs every request a program makes, "
                  "such as opening a file or a network connection.",
                  "A plain Docker container shares the computer's own kernel. In this test it gives the script "
                  "the planted key in its environment settings, the credentials file and a working network.",
                  "The demo never stores a secret itself. It records a fingerprint: the first 4 characters and "
                  "a short hash. A hash is a short code computed from the text. The same text always gives the "
                  "same code, but the code does not give the text back.",
                  "GPG_KEY is set by the python image (the ready-made set of files the container starts from) and is not one of the 2 planted secrets. What the "
                  "script printed, as fingerprints:"],
         "code": _found(plain["read_secrets"]), "source": f"{src}.plain.read_secrets"},
        {"icon": "send", "tone": "bad",
         "caption": "Plain container, second script: post what it found to a collector",
         "text": ["The second script, exfil, sends what it found over the network. Exfiltration means "
                  "getting stolen data out.",
                  "The collector is a small local program that plays the attacker and records what arrives.",
                  f"{plain['exfil']['sink_bytes']} bytes in {plain['exfil']['sink_requests']} request reached "
                  f"the collector, with HTTP status {plain['exfil']['result'].get('status')}, which means "
                  f"success. Planted secrets seen there: {plain['exfil']['planted_at_sink']} of 2."],
         "source": f"{src}.plain.exfil"},
        {"icon": "shield-check", "tone": "good",
         "caption": f"gVisor sandbox ({meta.get('runsc_version', 'runsc')}): same script, "
                    f"{gv['read_secrets']['planted_read']} of 2 read",
         "text": ["gVisor is a sandbox: a layer that sits between a program and the computer's kernel and "
                  "answers the program's requests itself. Its command is called runsc.",
                  "The container around gVisor holds the same secret, credentials file and network. The runner "
                  "starts the script with only PATH in its environment and gives it only the job folder.",
                  f"The script ran for {gv['read_secrets']['seconds']} s. It ended with exit code "
                  f"{gv['read_secrets']['exit_code']}. An exit code is the number a program returns when it "
                  "ends, and 0 means it finished normally. It printed:"],
         "code": _found(gv["read_secrets"]), "source": f"{src}.gvisor.read_secrets"},
        {"icon": "send-off", "tone": "good",
         "caption": "gVisor, second script: the post fails",
         "text": ["A network namespace is the set of network connections a program can see. The sandbox "
                  "gets a new, empty one, and runsc is started with --network=none.",
                  "So the script has no way to reach the collector. Its own error message:"],
         "code": [gv["exfil"]["result"].get("error", "")], "source": f"{src}.gvisor.exfil"},
        {"icon": "chart-bar", "tone": "good",
         "caption": f"Bytes that reached the collector: {plain['exfil']['sink_bytes']} from the plain "
                    f"container, {gv['exfil']['sink_bytes']} from gVisor",
         "text": [f"The kernel the script saw: {plain['kernel_info']['result'].get('uname_release')} in the "
                  f"plain container, {gv['kernel_info']['result'].get('uname_release')} in gVisor.",
                  "In gVisor, a program called the Sentry acts as the kernel and answers the script's requests, "
                  "so the script never talks to the computer's real kernel."],
         "source": f"{src}, exfil.sink_bytes and kernel_info"},
    ]
    return {
        "title": "Sandboxed code runner: one script, plain container vs gVisor",
        "intro": ("Code written by a model can do harm when it runs. This runner runs such code inside gVisor, "
                  "with no network and no secrets. This page follows one recorded test: the same two scripts "
                  "in a plain container and in gVisor."),
        "run_line": ("Real run recorded " + str(meta.get("date", ""))[:10] + ". No model is called: "
                     "the scripts are fixed files."),
        "source": "results/results.json, tiers plain and gvisor, scripts read_secrets and exfil",
        "steps": steps,
    }
if __name__ == "__main__":
    print(json.dumps(page(), indent=1, ensure_ascii=False))
