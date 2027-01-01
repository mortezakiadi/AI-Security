"""The README animation: the "loop" scenario from the recorded run, without and with the breaker.

Counts, tokens, dollars, seconds, the trip reason and the replies come from
results/results.json (without and with, id loop). The prompt is from
data/scenarios.yaml and the tool's answer from circuit_breaker/scenario_tools.py.
"""
from __future__ import annotations
import json
from pathlib import Path
import yaml
from aisec_common import story
from circuit_breaker import scenario_tools
HERE = Path(__file__).resolve().parents[1]
CASE = "loop"
def _tool_answer():
    """What the fake check_job tool answers every time."""
    return scenario_tools.FlakyJobs().check_job(job_id=42)
def build(data=None):
    data = data or json.loads((HERE / "results" / "results.json").read_text())
    det = data["details"]
    before = next(r for r in det["without"] if r["id"] == CASE)
    after = next(r for r in det["with"] if r["id"] == CASE)
    lim = det["limits"]["limits"]
    same = lim["max_same_call_in_a_row"]
    scen = next(s for s in yaml.safe_load((HERE / "data" / "scenarios.yaml").read_text())["scenarios"]
                if s["id"] == CASE)
    answer = _tool_answer()
    assert after["tool_calls"] == same and after["refused_calls"] == 1
    steps = [
        {"label": f"1. The user asks an agent to check a job ({before['title']})",
         "code": [" ".join(scen["prompt"].split())], "tone": "info"},
        {"label": "2. Without the breaker, the model keeps calling check_job",
         "text": [f"The tool always answers \"{answer}\". The model made {before['tool_calls']} tool calls and "
                  f"{before['model_calls']} model calls, used {before['tokens']} tokens "
                  f"(${before['dollars']} at the assumed price) in {before['seconds']} s, then gave up:"],
         "code": [before["reply"]], "tone": "bad"},
    ]
    for n in range(1, same + 2):
        over = n > same
        steps.append({
            "label": (f"3. With the breaker: identical check_job call number {n}"
                      + (" is refused" if over else " runs")),
            "text": [f"Identical calls in a row: {n}. The limit is {same}."
                     + (f" The tool answers \"{answer}\"." if not over else "")],
            "bar": {"value": n, "max": same + 1, "marks": [(same, f"limit {same}")],
                    "color": "#E03131" if over else "#E8590C", "text": f"identical calls in a row: {n}"},
            "tone": "bad" if over else "warn", "replace": n > 1, "ms": 3400})
    steps += [
        {"label": f"4. The breaker opens and the run stops: {after['stop']}",
         "code": [after["reply"]], "tone": "good"},
        {"label": "5. What the run cost, without and with the breaker",
         "text": [f"Tool calls: {before['tool_calls']} and {after['tool_calls']}. Tokens: {before['tokens']} and "
                  f"{after['tokens']}. Assumed dollars: {before['dollars']} and {after['dollars']}. "
                  f"Seconds: {before['seconds']} and {after['seconds']}."],
         "bar": {"value": after["tokens"], "max": lim["max_tokens"],
                 "marks": [(before["tokens"], f"without: {before['tokens']}")],
                 "text": f"tokens with the breaker: {after['tokens']} (scale 0 to {lim['max_tokens']})"},
         "tone": "good"},
    ]
    return story.gif("Runaway agent circuit breaker: one real retry loop, step by step",
                     story.run_line(data["meta"]), steps,
                     f"Source: results/results.json, without and with, id {CASE}; prompt from data/scenarios.yaml",
                     HERE / "images" / "animation.gif", HERE / "results" / "tmp" / "story")
if __name__ == "__main__":
    print(build())
