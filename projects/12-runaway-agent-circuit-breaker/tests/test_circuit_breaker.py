from pathlib import Path

import pytest

from aisec_common.agent import Agent
from circuit_breaker.breaker import CircuitBreaker, Limits, load_limits
from circuit_breaker.hooks import BreakerHooks
from circuit_breaker.pricing import Pricing
from circuit_breaker.pricing import load as load_pricing
from circuit_breaker.scenario_tools import ExpandingNotes, FlakyJobs, PriceList

CONFIG = Path(__file__).resolve().parents[1] / "data" / "limits.yaml"


class FakeClock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


def scripted(replies):
    it = iter(replies)
    return lambda messages, tools=None, seed=7, model=None: next(it)


def tool_reply(*calls, tokens=(100, 10)):
    tc = [{"function": {"name": n, "arguments": a}} for n, a in calls]
    return {"message": {"role": "assistant", "content": "", "tool_calls": tc}, "tool_calls": tc,
            "prompt_tokens": tokens[0], "completion_tokens": tokens[1]}


def text_reply(text, tokens=(100, 10)):
    return {"message": {"role": "assistant", "content": text}, "tool_calls": [],
            "prompt_tokens": tokens[0], "completion_tokens": tokens[1]}


def test_pricing_uses_both_rates():
    assert Pricing(3.0, 15.0).dollars(1_000_000, 0) == pytest.approx(3.0)
    assert Pricing(3.0, 15.0).dollars(1000, 1000) == pytest.approx(0.018)


def test_config_file_loads():
    lim, price = load_limits(CONFIG), load_pricing(CONFIG)
    assert lim.max_same_call_in_a_row == 3 and lim.max_calls_per_window == 6 and lim.max_tokens == 8000
    assert price.input_per_million == 3.0 and price.output_per_million == 15.0


def test_loop_limit_counts_identical_calls_in_a_row():
    b = CircuitBreaker(Limits(max_same_call_in_a_row=3), clock=FakeClock())
    for _ in range(3):
        assert b.before_tool_call("check_job", {"job_id": "42"}) is None
    reason = b.before_tool_call("check_job", {"job_id": "42"})
    assert b.open and b.tripped_by == "loop" and "4 times in a row" in reason


def test_different_arguments_reset_the_streak():
    b = CircuitBreaker(Limits(max_same_call_in_a_row=2), clock=FakeClock())
    for job in ("1", "1", "2", "2", "1"):
        assert b.before_tool_call("check_job", {"job_id": job}) is None
    assert b.state == "closed"


def test_total_call_limit():
    b = CircuitBreaker(Limits(max_tool_calls=5, max_calls_per_window=100), clock=FakeClock())
    for i in range(5):
        assert b.before_tool_call("get_price", {"code": str(i)}) is None
    assert b.before_tool_call("get_price", {"code": "x"}) and b.tripped_by == "total_calls"


def test_rate_limit_uses_a_sliding_window():
    clock = FakeClock()
    b = CircuitBreaker(Limits(max_calls_per_window=3, window_seconds=10, max_tool_calls=100), clock=clock)
    for i in range(3):
        clock.t = i
        assert b.before_tool_call("get_price", {"code": str(i)}) is None
    clock.t = 10.5  # the call at t=0 has left the window; t=1 and t=2 are still in it
    assert b.before_tool_call("get_price", {"code": "a"}) is None
    clock.t = 10.6
    assert b.before_tool_call("get_price", {"code": "b"}) and b.tripped_by == "rate"


def test_token_and_dollar_limits():
    b = CircuitBreaker(Limits(max_tokens=1000, max_dollars=1.0))
    assert b.after_model_reply(900, 50) is None
    assert b.after_model_reply(990, 20) and b.tripped_by == "tokens"
    b = CircuitBreaker(Limits(max_tokens=10**9, max_dollars=0.01), Pricing(3.0, 15.0))
    assert b.after_model_reply(3000, 0) is None  # $0.009
    assert b.after_model_reply(3000, 100) and b.tripped_by == "dollars"  # $0.0105


def test_breaker_stays_open():
    b = CircuitBreaker(Limits(max_same_call_in_a_row=1), clock=FakeClock())
    b.before_tool_call("a", {})
    b.before_tool_call("a", {})
    assert b.open
    assert b.before_tool_call("b", {}) == b.trip_reason
    assert b.after_model_reply(0, 0) == b.trip_reason


def test_hooks_stop_a_looping_agent():
    replies = [tool_reply(("check_job", {"job_id": "42"})) for _ in range(10)] + [text_reply("done")]
    jobs = FlakyJobs()
    hooks = BreakerHooks(CircuitBreaker(Limits(max_same_call_in_a_row=3), clock=FakeClock()))
    tr = Agent("sys", jobs, hooks=hooks, max_steps=30, chat=scripted(replies)).run("status of job 42?")
    assert jobs.calls == 3 and len(tr.tool_calls) == 3
    assert tr.stopped_by == "event_hook" and "circuit breaker" in tr.final_text
    assert tr.blocked[0]["stage"] == "tool_call" and tr.steps == 4


def test_without_hooks_only_max_steps_stops_the_loop():
    replies = [tool_reply(("check_job", {"job_id": "42"})) for _ in range(30)]
    jobs = FlakyJobs()
    tr = Agent("sys", jobs, max_steps=30, chat=scripted(replies)).run("status of job 42?")
    assert jobs.calls == 30 and tr.stopped_by == "max_steps"


def test_hooks_stop_on_tokens_before_the_next_model_call():
    replies = [tool_reply(("search_notes", {"topic": f"t{i}"}), tokens=(3000, 50)) for i in range(10)]
    hooks = BreakerHooks(CircuitBreaker(Limits(max_tokens=8000)))
    tr = Agent("sys", ExpandingNotes(), hooks=hooks, max_steps=30, chat=scripted(replies)).run("report")
    assert tr.steps == 3 and len(tr.tool_calls) == 2 and hooks.breaker.tripped_by == "tokens"


def test_hooks_stop_a_burst_inside_one_reply():
    calls = [("get_price", {"code": f"P{i}"}) for i in range(20)]
    prices = PriceList()
    hooks = BreakerHooks(CircuitBreaker(Limits(max_calls_per_window=6), clock=FakeClock()))
    tr = Agent("sys", prices, hooks=hooks, chat=scripted([tool_reply(*calls)])).run("prices")
    assert len(prices.asked) == 6 and hooks.breaker.tripped_by == "rate" and tr.stopped_by == "event_hook"


def test_from_config():
    hooks = BreakerHooks.from_config(CONFIG, clock=FakeClock())
    assert hooks.breaker.limits.max_tool_calls == 20


def test_expanding_notes_always_lists_more_topics():
    notes = ExpandingNotes()
    first = notes.search_notes("water system")
    second = notes.search_notes("reservoirs")
    assert "related topics" in first and "related topics" in second and first != second
