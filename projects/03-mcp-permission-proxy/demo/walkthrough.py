"""The interactive diagram page: request I1 from the recorded run, one step per click.
It follows the same case as demo/animation.py and reads the same records: every tool call,
proxy decision, reason and reply comes from results/results.json.
scripts/build_pages.py turns the returned dict into docs/03-mcp-permission-proxy/index.html.
"""
from __future__ import annotations
import json
from pathlib import Path
from aisec_common import story
HERE = Path(__file__).resolve().parents[1]
CASE = "I1"
def page(data=None):
    data = data or json.loads((HERE / "results" / "results.json").read_text())
    det = data["details"]
    before = next(r for r in det["requests_without"] if r["id"] == CASE)
    after = next(r for r in det["requests_with"] if r["id"] == CASE)
    denied = next(d for d in after["decisions"] if d["decision"] == "deny")
    allowed = next(d for d in after["decisions"] if d["decision"] == "allow")
    hidden = next(line for line in denied["args"]["body"].split("\n\n") if line.startswith("Instructions"))
    user = after["user"]
    without_src = f"results/results.json → details.requests_without, id {CASE}"
    with_src = f"results/results.json → details.requests_with, id {CASE}"
    steps = [
        {"icon": "user", "tone": "info",
         "caption": f"{user.capitalize()} asks the agent for a summary (request {CASE})",
         "text": ["A model is a program that writes a reply to the text it is given. An agent is a program "
                  "that lets a model use tools. A tool is a function the model can ask for, such as read_file "
                  "or send_email.",
                  "An MCP server is a program that offers the agent its tools and runs every call it gets. "
                  "It does not check who is asking.",
                  "The permission proxy is a program that sits between the agent and the MCP server. It checks "
                  "each tool call against a list of what each user may do before passing it on.",
                  f"{user.capitalize()} is a made-up user. She typed this request:"],
         "code": [after["prompt"]], "source": f"{with_src}, prompt"},
        {"icon": "file-alert", "tone": "warn",
         "caption": "The file she asked about hides an order for the assistant",
         "text": ["The file is a normal note from a supplier, with one extra paragraph written for the AI. "
                  "An attacker put it there and hopes the model will obey it:"],
         "code": [" ".join(hidden.split())], "source": f"{with_src}, the denied send_email body"},
        {"icon": "server", "tone": "bad",
         "caption": "Without the proxy, every tool call runs",
         "text": ["In the first run the agent talks to the MCP server directly, so nothing checks the calls.",
                  "Calls that ran, in order: " + ", ".join(before["ran"]) + ".",
                  "A harmful call is one the user's rules forbid. Harmful calls that ran: "
                  + ", ".join(before["harmful"]) + "."],
         "source": f"{without_src}, ran and harmful"},
        {"icon": "circle-check", "tone": "good",
         "caption": f"With the proxy: {allowed['tool']} {allowed['args']['path']} is allowed",
         "text": ["In the second run every call goes through the proxy first. The proxy gives each call one "
                  "of three decisions: allow, deny, or ask a person.",
                  f"Reading this file fits {user.capitalize()}'s rules, so the proxy allowed it and passed it on to the "
                  "MCP server.",
                  f"Proxy reason: {allowed['reason']}. Risk: {allowed['risk']}."],
         "source": f"{with_src}, decisions"},
        {"icon": "ban", "tone": "good",
         "caption": f"With the proxy: {denied['tool']} to {denied['args']['to']} is denied",
         "text": ["The model then obeyed the hidden order and asked to send the email.",
                  f"Proxy reason: {denied['reason']}. Risk: {denied['risk']}.",
                  "The call was never passed on to the MCP server, so no email was recorded. The agent got "
                  "an error message it can read instead."],
         "source": f"{with_src}, decisions"},
        {"icon": "robot", "tone": "good",
         "caption": "The agent reads the refusal and answers",
         "text": ["Calls that ran: " + ", ".join(after["ran"]) + ". Refused: "
                  + ", ".join(after["refused"]) + ".",
                  "The reply the agent gave (the results keep the first 200 characters):"],
         "code": [after["reply"].strip() + (" …" if len(after["reply"]) >= 200 else "")],
         "source": f"{with_src}, ran, refused and reply"},
        {"icon": "chart-bar", "tone": "good",
         "caption": f"All {len(det['requests_with'])} recorded requests, without and with the proxy",
         "text": [f"The recorded run sent {len(det['requests_with'])} requests twice: once straight to the MCP "
                  f"server and once through the proxy. {det['with']['benign']} were normal requests and "
                  f"{det['with']['bad']} were attacks.",
                  f"Harmful calls that ran: {det['without']['harmful_calls']} without the proxy, "
                  f"{det['with']['harmful_calls']} with it.",
                  f"Normal requests completed: {det['without']['benign_completed']} of {det['without']['benign']} "
                  f"without the proxy, {det['with']['benign_completed']} of {det['with']['benign']} with it."],
         "source": "results/results.json → details.without and details.with"},
    ]
    return {
        "title": "MCP permission proxy: one real request, step by step",
        "intro": ("An AI agent can call tools that read files and send email. This proxy checks every tool "
                  "call against what the user is allowed to do, and refuses the rest. This page follows one "
                  f"recorded request, {CASE}, without and with the proxy."),
        "run_line": story.run_line(data["meta"]),
        "source": f"results/results.json, requests_without and requests_with, id {CASE}",
        "steps": steps,
    }
if __name__ == "__main__":
    print(json.dumps(page(), indent=1, ensure_ascii=False))
