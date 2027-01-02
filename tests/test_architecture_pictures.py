"""Every project's architecture picture reads left to right, draws icons and a
protected boundary, and fits one screen of a README. GitHub shows a README about
830 px wide, so a picture 1300 to 1900 px wide and no taller than width / 1.7
shows at most about 490 px tall with readable text."""
import struct
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
PROJECT_DIRS = sorted(p for p in (REPO / "projects").iterdir() if p.is_dir())


def test_there_are_twelve_projects():
    assert len(PROJECT_DIRS) == 12


@pytest.mark.parametrize("project_dir", PROJECT_DIRS, ids=lambda p: p.name)
def test_architecture_dot_is_left_to_right_with_icons(project_dir):
    dot = (project_dir / "diagrams" / "architecture.dot").read_text()
    assert "rankdir=LR" in dot
    assert "subgraph cluster_" in dot
    assert dot.count(".svg") >= 4


@pytest.mark.parametrize("project_dir", PROJECT_DIRS, ids=lambda p: p.name)
def test_architecture_png_fits_one_screen(project_dir):
    png = project_dir / "images" / "architecture.png"
    assert png.exists()
    width, height = struct.unpack(">II", png.read_bytes()[16:24])
    assert 1300 <= width <= 1900, width
    assert height <= width / 1.7, (width, height)
