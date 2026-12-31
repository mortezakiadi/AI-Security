import importlib.util
import json
import os
from pathlib import Path

import pytest

from aisec_common import results

REPO = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("render_results", REPO / "scripts" / "render_results.py")
rr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rr)


def test_results_writer_shape(tmp_path):
    home = os.path.expanduser("~")
    data = results.write(tmp_path, {"with_model": False}, [{"metric": "leaks", "without": 5, "with": 0}],
                         "Leaks fell from 5 to 0.", {"note": f"{home}/x"}, "before text", "after text")
    saved = json.loads((tmp_path / "results" / "results.json").read_text())
    assert saved == data
    assert set(saved) == {"meta", "summary_rows", "headline", "details"}
    assert {"seed", "temperature", "date", "command"} <= set(saved["meta"])
    assert saved["details"]["note"] == "~/x"
    assert (tmp_path / "results" / "before.log").read_text() == "before text"


def test_block_replacement(tmp_path):
    proj = tmp_path / "p"
    results.write(proj, {"with_model": False}, [{"metric": "a | b", "without": "3/10", "with": "0/10"}], "Fell.")
    (proj / "README.md").write_text(f"# T\n\nintro\n\n{rr.START}\nold\n{rr.END}\n\nafter\n")
    new = rr.render_project(proj)
    assert "old" not in new and "| a \\| b | 3/10 | 0/10 |" in new
    assert new.startswith("# T\n\nintro") and new.endswith("after\n")
    assert rr.render_project(proj, write=False) == new  # idempotent


def test_missing_marker_raises(tmp_path):
    with pytest.raises(ValueError):
        rr.replace_block("no markers", "x")
