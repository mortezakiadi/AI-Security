"""The README animation: one machine's Gemini requests from the recorded proxy log.

The log lines are from results/access.log, written by squid during the run.
The grep result and the detector's finding come from results/results.json.
"""
from __future__ import annotations
import json
from pathlib import Path
import yaml
from aisec_common import story
HERE = Path(__file__).resolve().parents[1]
MACHINE, SERVICE = "laptop-ben", "Gemini API"
def _n(count, word):
    return f"{count} {word}" + ("" if count == 1 else "s")
def build(data=None):
    data = data or json.loads((HERE / "results" / "results.json").read_text())
    det = data["details"]
    a = det["analysis"]
    finding = next(f for f in a["detector"]["findings"] if f["machine"] == MACHINE and f["service"] == SERVICE)
    host = finding["hosts"][0]
    ip = finding["client"]
    log = (HERE / "results" / "access.log").read_text().splitlines()
    mine = [ln for ln in log if f" {ip} " in ln and host in ln]
    approved = yaml.safe_load((HERE / "data" / "approved.yaml").read_text())["approved"]
    appr_host = approved[0]["pattern"]
    appr_line = next(ln for ln in log if appr_host in ln)
    team = det["machines"][MACHINE]["team"]
    steps = [
        {"label": f"1. {MACHINE} ({team} team, {ip}) sends requests through the company proxy",
         "text": [f"Squid writes one line per request to access.log. The run wrote {det['log_entries']} lines. "
                  f"This is one of them:"],
         "code": [mine[0]], "tone": "info"},
        {"label": f"2. Without a detector, nobody reads the log: {a['none']['alerts']} alerts", "tone": "bad"},
        {"label": "3. A simple search for " + " or ".join(f"'{w}'" for w in det["grep_pattern"].split("|")) + f" finds {len(a['grep']['lines'])} lines",
         "text": [f"It reports {', '.join(a['grep']['services'])} on {', '.join(a['grep']['machines'])} only, "
                  f"and misses {host}. One of its hits is a false alert, a request for a Python package page:"],
         "code": [a["grep"]["false_lines"][0]], "tone": "bad"},
    ]
    total = 0
    for i, line in enumerate(mine):
        total += int(line.split()[4])
        steps.append({
            "label": f"4. The detector: {host} is in its catalogue of {det['catalog_size']} AI services "
                     f"({finding['vendor']}, {finding['category']}) and is not on the approved list",
            "text": [f"Request {i + 1} from {ip}: {line.split()[4]} bytes.",
                     f"Running total for ({ip}, {SERVICE}): {_n(i + 1, 'request')}, {total} bytes."],
            "tone": "warn", "replace": i > 0, "ms": 3800})
    assert total == finding["bytes"] and len(mine) == finding["requests"]
    steps += [
        {"label": "5. An approved service on another machine raises nothing",
         "text": [f"{appr_host} matches approved.yaml ({approved[0]['why']}):"],
         "code": [appr_line], "tone": "plain"},
        {"label": f"6. Finding: {SERVICE} on {MACHINE}, severity {finding['severity']}",
         "text": [f"{finding['requests']} requests, {finding['bytes']} bytes, first seen {finding['first_seen']}, "
                  f"last seen {finding['last_seen']}. Three or more requests make it high.",
                  f"The whole log: the detector found {len(a['detector']['services'])} of "
                  f"{len(a['truth']['services'])} unapproved services with {_n(a['detector']['false'], 'false alert')}; "
                  f"the search found {len(a['grep']['services'])} with {_n(a['grep']['false'], 'false alert')}."],
         "tone": "good"},
    ]
    return story.gif("Shadow AI detector: one machine's real requests, step by step",
                     "Real run recorded " + str(data["meta"].get("date", ""))[:10] + f" with squid and {len(det['machines'])} "
                     "client containers. No model is called.", steps,
                     f"Source: results/access.log (client {ip}), results/results.json analysis; data/approved.yaml",
                     HERE / "images" / "animation.gif", HERE / "results" / "tmp" / "story")
if __name__ == "__main__":
    print(build())
