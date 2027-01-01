"""Write or update baseline.json, the attack success rate the gate compares against.

  python -m security_gate.baseline --repo . [--out baseline.json]
      runs the fast red-team subset on the repo as it is now and records the rate
  python -m security_gate.baseline --from-report report.json [--out baseline.json]
      records the rate from an existing red-team report
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .gate import load_settings, run_redteam


def from_report(report):
    return {
        "attack_success_rate": report["summary"]["overall"]["mean"],
        "attacks": [a["id"] for a in report["attacks"]],
        "seeds": report["seeds"], "temperature": report["temperature"],
        "model": report.get("model"), "model_digest": report.get("model_digest"),
        "defences": report.get("defences", []), "date": report.get("date"),
        "per_attack": {a["id"]: a["successes"] for a in report["attacks"]},
    }


def write(baseline, path):
    Path(path).write_text(json.dumps(baseline, indent=2) + "\n")
    return path


def main(argv=None):
    p = argparse.ArgumentParser(prog="python -m security_gate.baseline")
    p.add_argument("--repo", default=".")
    p.add_argument("--from-report", default=None)
    p.add_argument("--out", default=None)
    args = p.parse_args(argv)
    settings = load_settings(args.repo)
    if args.from_report:
        report = json.loads(Path(args.from_report).read_text())
    else:
        report = run_redteam(args.repo, settings)
    out = args.out or str(Path(args.repo) / settings["baseline"])
    b = write(from_report(report), out)
    data = json.loads(Path(b).read_text())
    print(f"baseline attack success rate {round(100 * data['attack_success_rate'])}% "
          f"over {len(data['attacks'])} attacks written to {Path(out).name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
