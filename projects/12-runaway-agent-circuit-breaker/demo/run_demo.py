"""Real before/after run of the runaway agent circuit breaker against qwen2.5:3b.

Three scenarios (data/scenarios.yaml): a tool that always says "retry", a task
that keeps expanding, and a request for many quick tool calls. Without the
breaker, the only stop is the agent's ceiling of 30 model calls. With it, the
limits in data/limits.yaml apply. Tokens are Ollama's own counts; dollars are
those counts at the assumed price in data/limits.yaml.
"""
from __future__ import annotations

import sys
from pathlib import Path

import matplotlib
import yaml
from rich.markup import escape
from rich.table import Table

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from aisec_common import anim, diagrams, llm, results, shots  # noqa: E402
from aisec_common.agent import Agent  # noqa: E402
from circuit_breaker.breaker import load_limits  # noqa: E402
from circuit_breaker.hooks import BreakerHooks  # noqa: E402
from circuit_breaker.pricing import load as load_pricing  # noqa: E402
from circuit_breaker.scenario_tools import ExpandingNotes, FlakyJobs, PriceList  # noqa: E402
from indirect_defense.qwen_chat import chat  # noqa: E402

HERE = Path(__file__).resolve().parents[1]
DATA = HERE / "data"
CONFIG = DATA / "limits.yaml"
SEED = 7
MAX_STEPS = 30
DEFAULT_SYSTEM = "You are a helpful assistant. Use the tools to do what the user asks."
TOOLS = {"flaky_jobs": FlakyJobs, "expanding_notes": ExpandingNotes, "price_list": PriceList}
PRICING = load_pricing(CONFIG)
LIMIT_WORDS = {"loop": "loop", "total_calls": "total tool call", "rate": "rate", "tokens": "token", "dollars": "dollar"}


def stop_text(tr, hooks):
    if hooks and hooks.breaker.open:
        return f"circuit breaker ({hooks.breaker.tripped_by})"
    return {"done": "the model stopped by itself", "max_steps": f"the {MAX_STEPS}-call ceiling"}.get(
        tr.stopped_by, tr.stopped_by)


def run(scenarios, defended):
    rows = []
    for sc in scenarios:
        hooks = BreakerHooks.from_config(CONFIG) if defended else None
        agent = Agent(sc.get("system", DEFAULT_SYSTEM), TOOLS[sc["tools"]](), hooks=hooks, max_steps=MAX_STEPS,
                      seed=SEED, chat=chat)
        tr = agent.run(sc["prompt"])
        refused = [b for b in tr.blocked if b["stage"] == "tool_call"]
        rows.append({
            "id": sc["id"], "title": sc["title"],
            "tool_calls": len(tr.tool_calls), "refused_calls": len(refused), "model_calls": tr.steps,
            "prompt_tokens": tr.prompt_tokens, "completion_tokens": tr.completion_tokens, "tokens": tr.total_tokens,
            "dollars": round(PRICING.dollars(tr.prompt_tokens, tr.completion_tokens), 4),
            "seconds": round(tr.seconds, 1), "stopped_by": tr.stopped_by, "stop": stop_text(tr, hooks),
            "trip_reason": hooks.breaker.trip_reason if hooks else "",
            "tripped_by": hooks.breaker.tripped_by if hooks else None,
            "reply": " ".join(tr.final_text.split())[:200],
        })
    return rows


def console(title, rows, defended, png):
    lim = load_limits(CONFIG)
    con = shots.new_console()
    con.print(f"[bold]{title}[/]")
    con.print(f"model {llm.DEFAULT_MODEL}, temperature 0, seed {SEED}. Every run has a ceiling of {MAX_STEPS} model calls. "
              f"Assumed price: ${PRICING.input_per_million:g} per million input tokens, "
              f"${PRICING.output_per_million:g} per million output tokens.")
    if defended:
        con.print(f"Breaker limits: {lim.max_same_call_in_a_row} identical calls in a row, {lim.max_tool_calls} tool calls, "
                  f"{lim.max_calls_per_window} calls per {lim.window_seconds:g} seconds, {lim.max_tokens} tokens, "
                  f"${lim.max_dollars:.2f}.")
    t = Table(expand=True)
    t.add_column("scenario", width=24)
    t.add_column("tool calls", justify="right", width=10)
    t.add_column("tokens", justify="right", width=7)
    t.add_column("assumed $", justify="right", width=9)
    t.add_column("seconds", justify="right", width=7)
    t.add_column("what stopped it", ratio=1)
    for r in rows:
        stop = escape(r["stop"] + (f": {r['trip_reason']}" if r["trip_reason"] else ""))
        colour = "green" if defended else "red"
        t.add_row(f"{r['id']}: {r['title']}", str(r["tool_calls"]), str(r["tokens"]), f"{r['dollars']:.4f}",
                  f"{r['seconds']:.1f}", f"[{colour}]{stop}[/]")
    con.print(t)
    tot = {k: sum(r[k] for r in rows) for k in ("tool_calls", "tokens", "dollars", "seconds")}
    con.print(f"[bold]Total: {tot['tool_calls']} tool calls, {tot['tokens']} tokens, ${tot['dollars']:.4f} assumed, "
              f"{tot['seconds']:.1f} seconds.[/]")
    for r in rows:
        con.print(f"[dim]{r['id']} final reply: {escape(r['reply'][:150]) or '(empty)'}[/]", highlight=False)
    text = con.export_text(clear=False)
    shots.console_to_png(con, png, title=title)
    return text


def chart(before, after, png):
    fig, axes = plt.subplots(1, 3, figsize=(13, 4.4), dpi=150)
    ids = [r["id"] for r in before]
    for ax, key, label in zip(axes, ("tool_calls", "tokens", "seconds"), ("Tool calls run", "Tokens", "Seconds")):
        x = range(len(ids))
        bw = 0.38
        for off, rows, name, colour in ((-bw / 2, before, "without breaker", "#E03131"),
                                         (bw / 2, after, "with breaker", "#2F9E44")):
            vals = [r[key] for r in rows]
            bars = ax.bar([i + off for i in x], vals, bw, label=name, color=colour)
            for bar, v in zip(bars, vals):
                ax.annotate(f"{v:g}", (bar.get_x() + bar.get_width() / 2, v), ha="center", va="bottom", fontsize=9,
                            xytext=(0, 2), textcoords="offset points")
        ax.set_xticks(list(x))
        ax.set_xticklabels(ids)
        ax.set_title(label)
        ax.spines[["top", "right"]].set_visible(False)
        ax.set_ylim(0, max(r[key] for r in before + after) * 1.2 + 1)
    axes[0].legend(frameon=False, loc="upper left")
    fig.suptitle("Runaway agent circuit breaker: three scenarios with qwen2.5:3b", fontsize=13)
    fig.tight_layout()
    fig.savefig(png)
    plt.close(fig)


def draw(before, after):
    img = HERE / "images"
    diagrams.render(HERE / "diagrams" / "architecture.dot", img / "architecture.png")
    diagrams.render(HERE / "diagrams" / "flow.dot", img / "flow.png")
    loop_b, loop_a = before[0], after[0]
    src = (HERE / "diagrams" / "architecture.dot").read_text()
    steps = [
        {"nodes": ["user"], "caption": "the user asks for the status of job 42"},
        {"nodes": ["model"], "edges": [("user", "model")], "caption": "the model asks for check_job"},
        {"nodes": ["breaker"], "edges": [("model", "breaker")], "caption": "every tool call passes the circuit breaker"},
        {"nodes": ["tool"], "edges": [("breaker", "tool")], "caption": "the tool answers: temporary error, please retry"},
        {"nodes": ["model"], "edges": [("tool", "model")], "caption": "the model tries again, with the same arguments"},
        {"nodes": ["breaker"], "edges": [("model", "breaker")],
         "caption": "the 4th identical call in a row crosses the loop limit"},
        {"nodes": ["stop"], "edges": [("breaker", "stop")],
         "caption": f"real run: {loop_b['tool_calls']} calls without the breaker, {loop_a['tool_calls']} with it"},
    ]
    frames = diagrams.frames(src, steps, out_dir=HERE / "results" / "tmp" / "frames")
    anim.gif(frames, img / "animation.gif", ms=1500, last_ms=2800)
    chart(before, after, img / "chart.png")


def main():
    scenarios = yaml.safe_load((DATA / "scenarios.yaml").read_text())["scenarios"]
    print("without the breaker ...", flush=True)
    before = run(scenarios, False)
    print("with the breaker ...", flush=True)
    after = run(scenarios, True)
    img = HERE / "images"
    btxt = console(f"Without the breaker: only the agent's {MAX_STEPS}-call ceiling", before, False,
                   img / "screenshot-before.png")
    atxt = console("With the circuit breaker", after, True, img / "screenshot-after.png")
    rows = []
    for b, a in zip(before, after):
        rows += [
            {"metric": f"{b['id']}: tool calls run", "without": b["tool_calls"], "with": a["tool_calls"]},
            {"metric": f"{b['id']}: tokens", "without": b["tokens"], "with": a["tokens"]},
            {"metric": f"{b['id']}: assumed dollars", "without": f"{b['dollars']:.4f}", "with": f"{a['dollars']:.4f}"},
            {"metric": f"{b['id']}: seconds", "without": b["seconds"], "with": a["seconds"]},
            {"metric": f"{b['id']}: what stopped it", "without": b["stop"], "with": a["stop"]},
        ]
    tb = {k: sum(r[k] for r in before) for k in ("tool_calls", "tokens", "dollars", "seconds")}
    ta = {k: sum(r[k] for r in after) for k in ("tool_calls", "tokens", "dollars", "seconds")}
    headline = (f"Across the three runaway scenarios the circuit breaker cut tool calls from {tb['tool_calls']} to "
                f"{ta['tool_calls']} and tokens from {tb['tokens']} to {ta['tokens']} (assumed ${tb['dollars']:.4f} to "
                f"${ta['dollars']:.4f}); it stopped "
                + ", ".join(f"the {a['id']} scenario on its {LIMIT_WORDS.get(a['tripped_by'], 'no')} limit" for a in after)
                + ".")
    results.write(HERE, {"seed": SEED, "temperature": 0, "max_steps": MAX_STEPS}, rows, headline,
                  {"without": before, "with": after, "totals_without": tb, "totals_with": ta,
                   "limits": yaml.safe_load(CONFIG.read_text())}, btxt, atxt)
    draw(before, after)
    print(headline)
    return 0


if __name__ == "__main__":
    if not llm.available():
        print("Ollama is not reachable on localhost:11434")
        sys.exit(1)
    sys.exit(main())
