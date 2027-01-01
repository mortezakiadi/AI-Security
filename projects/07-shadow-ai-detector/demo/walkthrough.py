"""The interactive diagram page: one machine's Gemini requests from the recorded proxy log, one step per click.
It follows the same case as demo/animation.py and reads the same records: the log lines come
from results/access.log (written by squid during the run), the search result and the
detector's finding from results/results.json, the approved service from data/approved.yaml.
scripts/build_pages.py turns the returned dict into docs/07-shadow-ai-detector/index.html.
"""
from __future__ import annotations
import json
from pathlib import Path
import yaml
HERE = Path(__file__).resolve().parents[1]
MACHINE, SERVICE = "laptop-ben", "Gemini API"
def _n(count, word):
    return f"{count} {word}" + ("" if count == 1 else "s")
def page(data=None):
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
    words = " or ".join(f"'{w}'" for w in det["grep_pattern"].split("|"))
    machine = f"the simulated company machine {MACHINE}"
    log_src = f"results/access.log, lines from client {ip} to {host}"
    find_src = f"results/results.json → details.analysis.detector.findings, {MACHINE} and {SERVICE}"
    steps = [
        {"icon": "device-laptop", "tone": "info",
         "caption": f"{MACHINE} ({team} team, {ip}) sends requests through the company proxy",
         "text": ["Shadow AI means staff using AI services that the company has not approved. The company has "
                  "no contract with that provider and does not know what data left.",
                  "A proxy is a server that makes web requests for the machines inside a company network. "
                  "The proxy in this run is squid.",
                  "The proxy writes a log: a text file with one log line per request. A line says when it "
                  "happened, which machine asked, which site it went to and how many bytes moved.",
                  f"The demo ran {_n(len(det['machines']), 'made-up machine')} as containers. A container is a "
                  f"small, separate computer environment. This page follows {machine}, whose network address "
                  f"is {ip}.",
                  f"Squid wrote {det['log_entries']} lines in the run. This is the first line for {MACHINE}'s "
                  f"requests to {host}:"],
         "code": [mine[0]], "source": log_src},
        {"icon": "eye-off", "tone": "bad",
         "caption": f"Without a detector, nobody reads the log: {_n(a['none']['alerts'], 'alert')}",
         "text": ["The log file keeps every line, but no person or program looks at it.",
                  f"An alert is a report that tells someone to look. Alerts raised without a detector: "
                  f"{a['none']['alerts']}."],
         "source": "results/results.json → details.analysis.none"},
        {"icon": "search", "tone": "bad",
         "caption": f"A simple search for {words} finds {_n(len(a['grep']['lines']), 'line')}",
         "text": ["A simple search looks for fixed words in each log line, the way many teams start.",
                  f"It reports {', '.join(a['grep']['services'])} on {', '.join(a['grep']['machines'])} only. "
                  f"It misses {host}, because that name holds neither word.",
                  f"It also raised {_n(a['grep']['false'], 'false alert')}. A false alert is a report about "
                  "something harmless. Here it is a request for a Python package page:"],
         "code": [a["grep"]["false_lines"][0]], "source": "results/results.json → details.analysis.grep"},
        {"icon": "list-search", "tone": "warn",
         "caption": f"{host} is in the detector's catalogue of {det['catalog_size']} AI services and is not "
                    "approved",
         "text": [f"The detector has a catalogue: a list of {det['catalog_size']} AI services and the host "
                  "names they use. A host name is the name of a site, such as the part after CONNECT in the "
                  "log line.",
                  f"{host} is in the catalogue as {SERVICE} from {finding['vendor']}, a {finding['category']}. "
                  "A model API is a web address that programs call to use an AI model.",
                  "The company also keeps a list of approved services. This host is not on it, so the detector "
                  f"starts counting the requests from {ip}."],
         "source": f"{find_src}; catalogue size from details.catalog_size"},
    ]
    total = 0
    for i, line in enumerate(mine):
        size = int(line.split()[4])
        total += size
        steps.append({
            "icon": "cloud-upload", "tone": "warn",
            "caption": f"Request {i + 1} from {ip}: {size} bytes",
            "text": [f"The fifth field of the log line is the number of bytes this request moved: {size}.",
                     f"Running total for {MACHINE} and {SERVICE}: {_n(i + 1, 'request')}, {total} bytes."],
            "code": [line], "source": log_src})
    assert total == finding["bytes"] and len(mine) == finding["requests"]
    steps += [
        {"icon": "circle-check", "tone": "plain",
         "caption": "An approved service on another machine raises nothing",
         "text": [f"{appr_host} matches the approved list in data/approved.yaml. The reason written there: "
                  f"{approved[0]['why']}.",
                  "So the detector reads this line and reports nothing:"],
         "code": [appr_line], "source": "data/approved.yaml and results/access.log"},
        {"icon": "alert-triangle", "tone": "good",
         "caption": f"Finding: {SERVICE} on {MACHINE}, severity {finding['severity']}",
         "text": ["A finding is one report from the detector: one machine and one unapproved service.",
                  f"{_n(finding['requests'], 'request')}, {finding['bytes']} bytes, first seen "
                  f"{finding['first_seen']}, last seen {finding['last_seen']}.",
                  "Severity says how urgent the finding is. Three or more requests make it high."],
         "source": find_src},
        {"icon": "chart-bar", "tone": "good",
         "caption": f"The whole log: the detector found {len(a['detector']['services'])} of "
                    f"{len(a['truth']['services'])} unapproved services",
         "text": [f"The demo called {len(a['truth']['services'])} unapproved AI services from "
                  f"{len(a['truth']['machines'])} machines.",
                  f"The detector found {len(a['detector']['services'])} of them, with "
                  f"{_n(a['detector']['false'], 'false alert')}.",
                  f"The simple search found {len(a['grep']['services'])}, with "
                  f"{_n(a['grep']['false'], 'false alert')}."],
         "source": "results/results.json → details.analysis (truth, detector, grep)"},
    ]
    return {
        "title": "Shadow AI detector: one machine's real requests, step by step",
        "intro": ("Staff sometimes use AI services the company has not approved. The proxy log already holds "
                  "the evidence, buried among ordinary lines. This detector reads the log and reports which "
                  f"machines called unapproved AI services. This page follows {machine} and its calls to the "
                  f"{SERVICE}."),
        "run_line": ("Real run recorded " + str(data["meta"].get("date", ""))[:10] + f" with squid and "
                     f"{len(det['machines'])} client containers. No model is called."),
        "source": f"results/access.log (client {ip}), results/results.json analysis; data/approved.yaml",
        "steps": steps,
    }
if __name__ == "__main__":
    print(json.dumps(page(), indent=1, ensure_ascii=False))
