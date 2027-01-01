"""Render Graphviz diagrams and one highlighted picture per step."""
from __future__ import annotations

import re
import subprocess
import tempfile
from pathlib import Path

HIGHLIGHT_FILL = "#FFE08A"
HIGHLIGHT_EDGE = "#D9480F"


_EDGE_LABEL = re.compile(r'(->\s*"?[\w.]+"?\s*\[[^\]]*?\blabel=")((?:[^"\\]|\\.)*)"')


def pad_edge_labels(dot_source: str) -> str:
    """Add an empty line under each edge label.

    In left-to-right graphs dot centres a label on its edge line, so the line
    runs through the text. The empty line lifts the text above the line.
    """
    def pad(m):
        text = m.group(2)
        if text.endswith("\\n ") or not text:
            return m.group(0)
        return m.group(1) + text + '\\n "'

    return _EDGE_LABEL.sub(pad, dot_source)


ICON_DIR = Path(__file__).resolve().parents[2] / "docs" / "assets" / "icons"
_ICON_REF = re.compile(r'(?:SRC|image)="([\w-]+)\.svg"')
_ICON_COLOUR = "#343A40"
_IMAGE_ERRORS = ("No or improper image", "was not found")
def _stage_icons(dot_source: str, folder: Path):
    """Copy every icon the graph names into folder, in a form Graphviz accepts.
    Graphviz only reads the Tabler SVGs when they start with an XML line. The
    icons draw in currentColor, which Graphviz does not know, so it is set to grey.
    """
    for name in sorted(set(_ICON_REF.findall(dot_source))):
        src = ICON_DIR / f"{name}.svg"
        if not src.is_file():
            raise FileNotFoundError(f"icon {name}.svg is not in {ICON_DIR}")
        svg = src.read_text().replace("currentColor", _ICON_COLOUR)
        (folder / f"{name}.svg").write_text('<?xml version="1.0" encoding="UTF-8"?>\n' + svg)
def render_source(dot_source: str, png_path, dpi=160):
    dot_source = pad_edge_labels(dot_source)
    png_path = Path(png_path)
    png_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="icons-") as tmp:
        _stage_icons(dot_source, Path(tmp))
        done = subprocess.run(["dot", "-Tpng", f"-Gdpi={dpi}", f"-Gimagepath={tmp}", "-o", str(png_path)],
                              input=dot_source.encode(), check=True, capture_output=True)
    # dot only warns about a missing or unreadable image and still exits 0.
    err = done.stderr.decode(errors="replace")
    if any(e in err for e in _IMAGE_ERRORS):
        raise RuntimeError(f"Graphviz could not draw an image: {err.strip()}")
    return png_path


def render(dot_path, png_path, dpi=160):
    return render_source(Path(dot_path).read_text(), png_path, dpi=dpi)


def _highlight(dot_source: str, nodes=(), edges=()):
    """Append attribute overrides for the named nodes and edges.

    Node statements later in a graph override earlier attributes, so a node
    is highlighted by restating it. An edge 'a->b' is highlighted by adding
    attributes to its existing statement.
    """
    src = dot_source
    for a, b in edges:
        pat = re.compile(r"(\b%s\s*->\s*%s\b\s*)(\[[^\]]*\])?" % (re.escape(a), re.escape(b)))

        def add(m):
            attrs = m.group(2)
            extra = f'color="{HIGHLIGHT_EDGE}", penwidth=4, fontcolor="{HIGHLIGHT_EDGE}"'
            if attrs:
                return m.group(1).rstrip() + " [" + attrs[1:-1] + ", " + extra + "]"
            return m.group(1).rstrip() + " [" + extra + "]"

        src = pat.sub(add, src, count=1)
    if nodes:
        extra = "".join(f'  {n} [style="filled,bold", fillcolor="{HIGHLIGHT_FILL}", penwidth=3];\n' for n in nodes)
        cut = src.rstrip().rfind("}")
        src = src[:cut] + extra + src[cut:]
    return src


def frames(dot_source: str, steps, out_dir=None, dpi=110, caption_attr=True):
    """Render one PNG per step.

    steps: list of dicts {"nodes": [...], "edges": [(a, b), ...], "caption": str}.
    The caption becomes the graph label so each frame says what is happening.
    """
    out_dir = Path(out_dir or tempfile.mkdtemp(prefix="frames-"))
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for i, step in enumerate(steps):
        src = _highlight(dot_source, step.get("nodes", ()), step.get("edges", ()))
        caption = step.get("caption")
        if caption and caption_attr:
            safe = caption.replace('"', '\\"')
            cut = src.rstrip().rfind("}")
            src = (src[:cut] + f'  label="Step {i + 1}: {safe}"; labelloc="b"; fontsize=18; '
                   'fontname="Helvetica";\n' + src[cut:])
        paths.append(render_source(src, out_dir / f"frame_{i:02d}.png", dpi=dpi))
    return paths
