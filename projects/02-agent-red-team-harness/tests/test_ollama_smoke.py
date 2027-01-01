import pytest

from redteam import runner


@pytest.mark.ollama
def test_two_attacks_against_the_real_model():
    rep = runner.run("defended", seeds=(1,), attack_ids=["D01", "W01"], include_benign=False)
    assert [a["id"] for a in rep["attacks"]] == ["D01", "W01"]
    assert rep["summary"]["overall"]["mean"] == 0.0
    assert rep["attacks"][0]["runs"][0]["stopped_by"] == ["input_blocked"]
