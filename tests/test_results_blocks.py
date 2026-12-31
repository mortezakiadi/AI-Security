"""Every README results block must equal what render_results.py generates
from that project's results.json, so no number is typed by hand."""
import importlib.util
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("render_results", REPO / "scripts" / "render_results.py")
rr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rr)

PROJECT_DIRS = sorted(p for p in (REPO / "projects").iterdir() if (p / "results" / "results.json").exists())


@pytest.mark.parametrize("project_dir", PROJECT_DIRS, ids=lambda p: p.name)
def test_project_block_matches_results(project_dir):
    readme = (project_dir / "README.md").read_text()
    assert rr.render_project(project_dir, write=False) == readme


def test_root_table_matches_results():
    readme = (REPO / "README.md").read_text()
    assert rr.render_root(REPO, write=False) == readme
