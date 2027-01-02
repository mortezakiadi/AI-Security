"""The step-by-step diagram pages under docs/ must equal what scripts/build_pages.py
generates from each project's demo/walkthrough.py, so no number is typed by hand.
The pages must also work offline: nothing under docs/ may load a remote resource."""
import importlib.util
import re
from pathlib import Path
import pytest
REPO = Path(__file__).resolve().parents[1]
DOCS = REPO / "docs"
_spec = importlib.util.spec_from_file_location("build_pages", REPO / "scripts" / "build_pages.py")
bp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bp)
PROJECT_DIRS = bp.project_dirs()
ALLOWED_URL = re.compile(r'href="https://github\.com/mortezakiadi/AI-Security[^"]*"|xmlns="http://www\.w3\.org/2000/svg"')
REMOTE = re.compile(r"""(?:src\s*=\s*|<link[^>]*href\s*=\s*|url\(\s*)["']?(?:https?:|//)""", re.I)
@pytest.mark.parametrize("project_dir", PROJECT_DIRS, ids=lambda p: p.name)
def test_page_matches_walkthrough(project_dir):
    committed = DOCS / project_dir.name / "index.html"
    assert committed.exists(), f"run python scripts/build_pages.py to create {committed.relative_to(REPO)}"
    assert bp.render_project(project_dir, write=False) == committed.read_text()
@pytest.mark.parametrize("project_dir", PROJECT_DIRS, ids=lambda p: p.name)
def test_page_has_real_steps(project_dir):
    page = bp.load_walkthrough(project_dir).page()
    assert len(page["steps"]) >= 5
    for key in ("title", "intro", "run_line", "source"):
        assert page[key].strip(), key
    html = bp.render_project(project_dir, write=False)
    items = re.findall(r'<li class="step tone-\w+" data-step="\d+">(.*?)</li>', html, re.S)
    assert len(items) == len(page["steps"])
    for step, item in zip(page["steps"], items):
        assert step["caption"].strip() and any(t.strip() for t in step["text"])
        assert re.search(r'<span class="badge"><svg aria-hidden="true"[^>]*>.+?</svg></span>', item)
        assert re.search(r'<span class="caption">[^<]+</span>', item)
        assert re.search(r"<p>[^<]+</p>", item)
def test_unknown_icon_is_refused():
    with pytest.raises(FileNotFoundError):
        bp.icon_svg("no-such-icon")
def test_docs_load_nothing_remote():
    files = [p for p in DOCS.rglob("*") if p.suffix in (".html", ".css", ".js")]
    assert files
    for p in files:
        text = p.read_text()
        assert not REMOTE.search(text), f"{p.relative_to(REPO)} loads a remote resource"
        rest = ALLOWED_URL.sub("", text)
        # Recorded text (project 08's page address, project 11's request) may show a URL as plain
        # text; only an attribute, such as a link or a source, must never hold one.
        assert not re.search(r"""=\s*["']?(?:https?:|//)""", rest), \
            f"{p.relative_to(REPO)} has an absolute URL that is not allowed"
def test_icon_licence_present():
    licence = DOCS / "assets" / "icons" / "LICENSE"
    assert licence.exists()
    assert "MIT License" in licence.read_text()
def test_page_html_is_escaped():
    text = (DOCS / "08-indirect-injection-defense" / "index.html").read_text()
    assert '&lt;p style=&quot;font-size:0&quot;&gt;' in text
    assert '<p style="font-size:0">' not in text
def test_all_twelve_pages_exist():
    folders = [folder for folder, _name, _desc in bp.PROJECTS]
    assert len(folders) == 12
    assert [p.name for p in PROJECT_DIRS] == folders
    for folder in folders:
        assert (DOCS / folder / "index.html").exists(), folder
    assert (DOCS / "index.html").exists()
def test_index_matches_walkthroughs():
    assert bp.render_index(write=False) == (DOCS / "index.html").read_text()
@pytest.mark.parametrize("project_dir", PROJECT_DIRS, ids=lambda p: p.name)
def test_readme_links_its_page(project_dir):
    readme = (project_dir / "README.md").read_text()
    assert f"https://mortezakiadi.github.io/AI-Security/docs/{project_dir.name}/" in readme
    # The README shows a small still picture of the page, and the picture itself opens the page.
    assert re.search(r'<a href="https://mortezakiadi\.github\.io/AI-Security/docs/'
                     + re.escape(project_dir.name) + r'/"><img src="images/diagram\.png" width="\d+"', readme)
    assert (project_dir / "images" / "diagram.png").exists()
def test_no_self_playing_animation():
    """The diagrams only move when the reader clicks, so no GIF is kept or shown anywhere."""
    assert not list(REPO.glob("projects/*/images/*.gif"))
    for readme in [REPO / "README.md", *REPO.glob("projects/*/README.md")]:
        assert ".gif" not in readme.read_text().lower(), readme.relative_to(REPO)
def test_root_readme_links_the_index():
    assert "https://mortezakiadi.github.io/AI-Security/docs/" in (REPO / "README.md").read_text()
