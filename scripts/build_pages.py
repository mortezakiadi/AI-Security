"""Build the step-by-step diagram pages under docs/ for GitHub Pages.
Usage:
  python scripts/build_pages.py           # write docs/<project>/index.html, and docs/index.html once all twelve exist
  python scripts/build_pages.py --check   # exit 1 if a committed page differs from a fresh build
Each page comes from that project's demo/walkthrough.py, which reads the same recorded
case as the README animation. No number on a page is typed by hand.
"""
from __future__ import annotations
import html
import importlib.util
import re
import sys
from pathlib import Path
REPO = Path(__file__).resolve().parents[1]
DOCS = REPO / "docs"
ICONS = DOCS / "assets" / "icons"
GITHUB = "https://github.com/mortezakiadi/AI-Security"
TONES = ("info", "warn", "bad", "good", "plain")
HOWTO = ("Press Next, or the right arrow key, to show the next step. "
         "Press Back, or the left arrow key, to go back.")
def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod
rr = _load("render_results", REPO / "scripts" / "render_results.py")
PROJECTS = rr.PROJECTS
def _e(text) -> str:
    return html.escape(str(text), quote=True)
def project_dirs(only_built=True):
    """Project folders in PROJECTS order; by default only those that have demo/walkthrough.py."""
    dirs = [REPO / "projects" / folder for folder, _n, _d in PROJECTS]
    return [d for d in dirs if (d / "demo" / "walkthrough.py").exists()] if only_built else dirs
def load_walkthrough(project_dir: Path):
    project_dir = Path(project_dir)
    nn = project_dir.name.split("-", 1)[0]
    return _load(f"walkthrough_{nn}", project_dir / "demo" / "walkthrough.py")
def icon_svg(name: str) -> str:
    """The vendored Tabler icon, inlined: class removed, hidden from screen readers, on one line."""
    path = ICONS / f"{name}.svg"
    if not path.exists():
        raise FileNotFoundError(f"icon {name!r} is not vendored in {ICONS.relative_to(REPO)}")
    svg = path.read_text()
    svg = re.sub(r'\s+class="[^"]*"', "", svg)
    svg = " ".join(svg.split()).replace("> <", "><").replace(" >", ">").replace(" />", "/>")
    return svg.replace("<svg ", '<svg aria-hidden="true" focusable="false" ', 1)
def _step_html(n: int, step: dict) -> str:
    tone = step.get("tone", "plain")
    if tone not in TONES:
        raise ValueError(f"step {n}: unknown tone {tone!r}")
    if not step.get("caption") or not step.get("text"):
        raise ValueError(f"step {n}: caption and text are required")
    body = [f"<p>{_e(t)}</p>" for t in step["text"]]
    body += [f"<pre><code>{_e(c)}</code></pre>" for c in step.get("code", [])]
    if step.get("source"):
        body.append(f'<p class="src">Source: {_e(step["source"])}</p>')
    detail = "\n".join(f"      {b}" for b in body)
    return (f'  <li class="step tone-{tone}" data-step="{n}">\n'
            f'    <button class="node" type="button" aria-expanded="true" aria-controls="detail-{n}">'
            f'<span class="badge">{icon_svg(step["icon"])}</span>'
            f'<span class="label"><span class="num">Step {n}</span>'
            f'<span class="caption">{_e(step["caption"])}</span></span></button>\n'
            f'    <div class="detail" id="detail-{n}">\n{detail}\n    </div>\n'
            f"  </li>")
def page_html(folder: str, page: dict) -> str:
    steps = page["steps"]
    items = "\n".join(_step_html(i, s) for i, s in enumerate(steps, 1))
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_e(page["title"])}</title>
<link rel="stylesheet" href="../assets/viewer.css">
</head>
<body>
<main>
<p class="toplinks"><a href="../">All twelve projects</a> <a href="{GITHUB}/tree/main/projects/{_e(folder)}">This project on GitHub</a></p>
<h1>{_e(page["title"])}</h1>
<p class="intro">{_e(page["intro"])}</p>
<p class="runline">{_e(page["run_line"])}</p>
<p class="howto">{_e(HOWTO)}</p>
<ol class="flow">
{items}
</ol>
<nav class="controls" aria-label="Steps">
  <button class="back" type="button">Back</button>
  <span class="status" aria-live="polite">Step 1 of {len(steps)}</span>
  <button class="next" type="button">Next</button>
  <button class="restart" type="button" hidden>Start again</button>
</nav>
<footer>
<p>Where the numbers come from: {_e(page["source"])}.</p>
<p>Icons: Tabler Icons, <a href="../assets/icons/LICENSE">MIT licence</a>.</p>
</footer>
</main>
<script src="../assets/viewer.js"></script>
</body>
</html>
"""
def render_project(project_dir: Path, write=True) -> str:
    project_dir = Path(project_dir)
    new = page_html(project_dir.name, load_walkthrough(project_dir).page())
    if write:
        out = DOCS / project_dir.name / "index.html"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(new)
    return new
def render_index(write=True) -> str:
    """docs/index.html: the twelve projects in order, each linking to its page."""
    cards = []
    for i, (folder, name, desc) in enumerate(PROJECTS, 1):
        project_dir = REPO / "projects" / folder
        if not (project_dir / "demo" / "walkthrough.py").exists():
            raise FileNotFoundError(f"{folder}/demo/walkthrough.py missing; the index needs all twelve pages")
        page = load_walkthrough(project_dir).page()
        cards.append(f"""  <li>
    <h2>{i}. <a href="{_e(folder)}/">{_e(name)}</a></h2>
    <p>{_e(desc)}</p>
    <p class="meta">{len(page["steps"])} steps. {_e(page["run_line"].rstrip("."))}.</p>
  </li>""")
    items = "\n".join(cards)
    new = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>AI security projects: step-by-step diagrams</title>
<link rel="stylesheet" href="assets/viewer.css">
</head>
<body>
<main>
<h1>AI security projects: step-by-step diagrams</h1>
<p class="intro">Each of the twelve projects protects an AI system against one kind of attack or mistake. Each page below follows one recorded case from that project's real run. The page shows one icon and its explanation each time you press Next.</p>
<ol class="projects">
{items}
</ol>
<footer>
<p>The code, the tests and the recorded results are on <a href="{GITHUB}">GitHub</a>.</p>
<p>Icons: Tabler Icons, <a href="assets/icons/LICENSE">MIT licence</a>.</p>
</footer>
</main>
</body>
</html>
"""
    if write:
        (DOCS / "index.html").write_text(new)
    return new
def _all_built() -> bool:
    return len(project_dirs()) == len(PROJECTS)
def main(argv):
    check = "--check" in argv
    stale = []
    for d in project_dirs():
        out = DOCS / d.name / "index.html"
        new = render_project(d, write=not check)
        if check and (not out.exists() or out.read_text() != new):
            stale.append(str(out.relative_to(REPO)))
        elif not check:
            print(f"{out.relative_to(REPO)} written")
    if _all_built():
        out = DOCS / "index.html"
        new = render_index(write=not check)
        if check and (not out.exists() or out.read_text() != new):
            stale.append(str(out.relative_to(REPO)))
        elif not check:
            print(f"{out.relative_to(REPO)} written")
    else:
        print(f"docs/index.html not built: {len(project_dirs())} of {len(PROJECTS)} projects have a walkthrough")
    if stale:
        print("out of date, run python scripts/build_pages.py:\n  " + "\n  ".join(stale))
        return 1
    return 0
if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
