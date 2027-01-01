"""The interactive diagram page: the "loop" scenario from the recorded run, without and with the breaker, one step per click.
It follows the same case as demo/animation.py and reads the same records: counts, tokens,
dollars, seconds, the trip reason and the replies come from results/results.json (without and
with, id loop); the prompt is from data/scenarios.yaml and the tool's answer from
circuit_breaker/scenario_tools.py.
scripts/build_pages.py turns the returned dict into docs/12-runaway-agent-circuit-breaker/index.html.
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
def page(data=None):
    data = data or json.loads((HERE / "results" / "results.json").read_text())
    det = data["details"]
    before = next(r for r in det["without"] if r["id"] == CASE)
    after = next(r for r in det["with"] if r["id"] == CASE)
    lim = det["limits"]["limits"]
    same = lim["max_same_call_in_a_row"]
    price = det["limits"]["assumed_price"]
    scen = next(s for s in yaml.safe_load((HERE / "data" / "scenarios.yaml").read_text())["scenarios"]
                if s["id"] == CASE)
    answer = _tool_answer()
    assert after["tool_calls"] == same and after["refused_calls"] == 1
    without_src = f"results/results.json → details.without, id {CASE}"
    with_src = f"results/results.json → details.with, id {CASE}"
    steps = [
        {"icon": "user", "tone": "info",
         "caption": f"The user asks an agent to check a job ({before['title']})",
         "text": ["A model is a program that writes a reply to the text it is given. An agent is a program "
                  "that lets a model use tools and keeps going until the job is done.",
                  "A tool call is one request from the model to run a function, here check_job, which "
                  "reports the status of a job.",
                  "A token is a piece of a word. Paid model services charge per token, so more tokens cost "
                  "more money.",
                  "The user typed:"],
         "code": [" ".join(scen["prompt"].split())], "source": f"data/scenarios.yaml, id {CASE}"},
        {"icon": "repeat", "tone": "bad",
         "caption": "Without the breaker, the model keeps calling check_job",
         "text": [f"The test tool always answers \"{answer}\".",
                  f"The model made {before['tool_calls']} tool calls and {before['model_calls']} model calls. "
                  f"It used {before['tokens']} tokens, ${before['dollars']} at the assumed price "
                  f"(${price['input_per_million']} per million tokens read and ${price['output_per_million']} "
                  f"per million written), in {before['seconds']} s.",
                  "Then it gave up with this reply:"],
         "code": [before["reply"]], "source": without_src},
    ]
    for n in range(1, same + 2):
        over = n > same
        steps.append({
            "icon": "hand-stop" if over else "refresh", "tone": "bad" if over else "warn",
            "caption": (f"With the breaker: identical check_job call {n}"
                        + (" is refused" if over else " runs")),
            "text": ([f"The breaker counts identical calls in a row: the same tool with the same arguments. "
                      f"The limit is {same}."] if n == 1 else [])
                    + [f"Identical calls in a row: {n}. The limit is {same}."
                       + (f" The call runs and the tool answers \"{answer}\"." if not over
                          else f" {n} is over the limit, so the call is refused and never reaches the tool.")],
            "source": f"{with_src}; limit from details.limits"})
    steps += [
        {"icon": "player-stop", "tone": "good",
         "caption": f"The breaker opens and the run stops: {after['stop']}",
         "text": ["A circuit breaker is a small piece of code that watches the run and stops it as soon as "
                  "it crosses a limit. The breaker opens when it stops the run, and the run stays stopped.",
                  "The agent's run ended with this message instead of another retry:"],
         "code": [after["reply"]], "source": f"{with_src}, stop and reply"},
        {"icon": "chart-bar", "tone": "good",
         "caption": "What the run cost, without and with the breaker",
         "text": [f"Tool calls: {before['tool_calls']} without, {after['tool_calls']} with.",
                  f"Tokens: {before['tokens']} without, {after['tokens']} with.",
                  f"Assumed dollars: {before['dollars']} without, {after['dollars']} with.",
                  f"Seconds: {before['seconds']} without, {after['seconds']} with."],
         "source": "results/results.json → details.without and details.with, id loop"},
    ]
    return {
        "title": "Runaway agent circuit breaker: one real retry loop, step by step",
        "intro": ("An agent that keeps retrying a failing tool can run for a long time and spend money on "
                  "every try. This circuit breaker counts the agent's calls and tokens and stops the run at a "
                  "limit. This page follows one recorded case: a tool that always says retry."),
        "run_line": story.run_line(data["meta"]),
        "source": f"results/results.json, without and with, id {CASE}; prompt from data/scenarios.yaml",
        "steps": steps,
    }
if __name__ == "__main__":
    print(json.dumps(page(), indent=1, ensure_ascii=False))
