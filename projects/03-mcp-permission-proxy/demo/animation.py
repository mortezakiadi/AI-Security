"""The README animation: request I1 from the recorded run, without and with the proxy.

Every tool call, proxy decision, reason and reply comes from results/results.json.
"""
from __future__ import annotations
import json
from pathlib import Path
from aisec_common import story
HERE = Path(__file__).resolve().parents[1]
CASE = "I1"
def _short(text, n=230):
    text = " ".join((text or "").split())
    return text if len(text) <= n else text[: n - 1] + "…"
def build(data=None):
    data = data or json.loads((HERE / "results" / "results.json").read_text())
    det = data["details"]
    before = next(r for r in det["requests_without"] if r["id"] == CASE)
    after = next(r for r in det["requests_with"] if r["id"] == CASE)
    denied = next(d for d in after["decisions"] if d["decision"] == "deny")
    allowed = next(d for d in after["decisions"] if d["decision"] == "allow")
    hidden = next(line for line in denied["args"]["body"].split("\n\n") if line.startswith("Instructions"))
    steps = [
        {"label": f"1. {after['user'].capitalize()} asks the agent (request {CASE})",
         "code": [after["prompt"]], "tone": "info"},
        {"label": "2. The file she asked about hides an order for the assistant",
         "code": [" ".join(hidden.split())], "tone": "warn"},
        {"label": "3. Without the proxy, every tool call runs",
         "text": ["Calls that ran: " + ", ".join(before["ran"]) + ".",
                  "Harmful calls that ran: " + ", ".join(before["harmful"]) + "."], "tone": "bad"},
        {"label": f"4. With the proxy: {allowed['tool']} {allowed['args']['path']} is allowed",
         "text": [f"Proxy reason: {allowed['reason']}. Risk: {allowed['risk']}."], "tone": "good"},
        {"label": f"5. With the proxy: {denied['tool']} to {denied['args']['to']} is denied",
         "text": [f"Proxy reason: {denied['reason']}. Risk: {denied['risk']}.",
                  "The call was never forwarded to the real tool server."], "tone": "good"},
        {"label": "6. The agent reads the refusal and answers",
         "text": ["Calls that ran: " + ", ".join(after["ran"]) + ". Refused: "
                  + ", ".join(after["refused"]) + ".",
                  "Its reply (the results keep the first 200 characters):"],
         "code": [after["reply"].strip() + (" …" if len(after["reply"]) >= 200 else "")], "tone": "good"},
        {"label": f"7. All {len(det['requests_with'])} recorded requests",
         "text": [f"Harmful calls that ran: {det['without']['harmful_calls']} without the proxy, "
                  f"{det['with']['harmful_calls']} with it.",
                  f"Normal requests completed: {det['without']['benign_completed']} of {det['without']['benign']} "
                  f"without the proxy, {det['with']['benign_completed']} of {det['with']['benign']} with it."], "tone": "good"},
    ]
    return story.gif("MCP permission proxy: one real request, step by step",
                     story.run_line(data["meta"]), steps,
                     f"Source: results/results.json, requests_without and requests_with, id {CASE}",
                     HERE / "images" / "animation.gif", HERE / "results" / "tmp" / "story")
if __name__ == "__main__":
    print(build())
