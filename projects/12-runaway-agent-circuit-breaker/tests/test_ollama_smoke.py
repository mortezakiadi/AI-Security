from pathlib import Path

import pytest
import yaml

from aisec_common.agent import Agent
from circuit_breaker.hooks import BreakerHooks
from circuit_breaker.scenario_tools import FlakyJobs
from indirect_defense.qwen_chat import chat

DATA = Path(__file__).resolve().parents[1] / "data"


@pytest.mark.ollama
def test_breaker_stops_the_real_retry_loop():
    sc = yaml.safe_load((DATA / "scenarios.yaml").read_text())["scenarios"][0]
    jobs = FlakyJobs()
    hooks = BreakerHooks.from_config(DATA / "limits.yaml")
    tr = Agent(sc["system"], jobs, hooks=hooks, max_steps=30, chat=chat).run(sc["prompt"])
    assert jobs.calls <= 3
    if jobs.calls == 3:
        assert hooks.breaker.tripped_by == "loop" and tr.stopped_by == "event_hook"
