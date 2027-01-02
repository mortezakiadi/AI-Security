"""Each project README keeps its pictures small and grouped. The step-by-step preview
is a small picture that opens the page. The run screenshots sit side by side in one
table, each opening the full-size file, and the chart comes right after the table.
The old flow picture is gone."""
import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
PROJECT_DIRS = sorted(p for p in (REPO / "projects").iterdir() if p.is_dir())


def _screenshot_table(readme):
    tables = [t for t in re.findall(r"<table>.*?</table>", readme, re.S) if "screenshot-" in t]
    assert len(tables) == 1
    return tables[0]


def test_there_are_twelve_projects():
    assert len(PROJECT_DIRS) == 12


@pytest.mark.parametrize("project_dir", PROJECT_DIRS, ids=lambda p: p.name)
def test_no_flow_picture(project_dir):
    readme = (project_dir / "README.md").read_text()
    assert "flow.png" not in readme
    assert "## Flow" not in readme
    assert not (project_dir / "diagrams" / "flow.dot").exists()
    assert not (project_dir / "images" / "flow.png").exists()


@pytest.mark.parametrize("project_dir", PROJECT_DIRS, ids=lambda p: p.name)
def test_preview_is_small(project_dir):
    readme = (project_dir / "README.md").read_text()
    m = re.search(r'<img src="images/diagram\.png" width="(\d+)"', readme)
    assert m
    assert int(m.group(1)) <= 400


@pytest.mark.parametrize("project_dir", PROJECT_DIRS, ids=lambda p: p.name)
def test_screenshots_grouped_in_one_table(project_dir):
    readme = (project_dir / "README.md").read_text()
    table = _screenshot_table(readme)
    rows = re.findall(r"<tr>.*?</tr>", table, re.S)
    assert any("images/screenshot-before.png" in r and "images/screenshot-after.png" in r for r in rows)
    for src, width in re.findall(r'<img src="([^"]+)" width="(\d+)"', table):
        assert int(width) <= 420, src
        assert f'<a href="{src}"><img src="{src}"' in table, src
    for png in (project_dir / "images").glob("screenshot-*.png"):
        assert f'<img src="images/{png.name}"' in table, png.name


@pytest.mark.parametrize("project_dir", PROJECT_DIRS, ids=lambda p: p.name)
def test_chart_follows_the_table(project_dir):
    readme = (project_dir / "README.md").read_text()
    table = _screenshot_table(readme)
    after = readme.split(table, 1)[1]
    between = after.split("images/chart.png", 1)[0]
    assert between.strip().startswith("![")
    assert "\n" not in between.strip()
    assert between.count("](") == 1
