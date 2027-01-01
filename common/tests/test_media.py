import pytest
from aisec_common import charts, diagrams, shots

DOT = """digraph G {
  rankdir=LR; node [shape=box, fontname="Helvetica"];
  user [label="User"]; fw [label="Firewall"]; model [label="Model"];
  user -> fw [label="prompt"]; fw -> model [label="clean prompt"];
}"""


def _is_png(p):
    return p.stat().st_size > 1000 and p.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


def test_diagram_frames_chart(tmp_path):
    (tmp_path / "g.dot").write_text(DOT)
    png = diagrams.render(tmp_path / "g.dot", tmp_path / "g.png")
    assert _is_png(png)
    frames = diagrams.frames(DOT, [{"nodes": ["user"], "caption": "user writes"},
                                   {"edges": [("user", "fw")], "caption": "firewall checks"},
                                   {"nodes": ["model"], "edges": [("fw", "model")], "caption": "model answers"}],
                             out_dir=tmp_path / "frames")
    assert len(frames) == 3 and all(_is_png(f) for f in frames)
    c = charts.before_after([{"metric": "leaks", "without": 9, "with": 1}], tmp_path / "c.png")
    assert _is_png(c)


def _icon_graph(icons):
    """Two boxes, left to right. Each box has an icon row when icons is given."""
    def node(name, text, icon):
        row = (f'<TR><TD FIXEDSIZE="TRUE" WIDTH="36" HEIGHT="36"><IMG SRC="{icon}" SCALE="TRUE"/></TD></TR>'
               if icons else "")
        return f'  {name} [label=<<TABLE BORDER="1" STYLE="rounded">{row}<TR><TD>{text}</TD></TR></TABLE>>];\n'
    return ('digraph G {\n  rankdir=LR; node [shape=plaintext, fontname="Helvetica"];\n'
            + node("user", "User", icons[0] if icons else "")
            + node("guard", "Firewall", icons[1] if icons else "")
            + "  user -> guard;\n}")
def test_diagram_draws_icons(tmp_path):
    with_icons = diagrams.render_source(_icon_graph(["user.svg", "shield-check.svg"]), tmp_path / "icons.png")
    plain = diagrams.render_source(_icon_graph(None), tmp_path / "plain.png")
    assert _is_png(with_icons) and _is_png(plain)
    assert with_icons.stat().st_size > plain.stat().st_size
def test_diagram_unknown_icon_fails(tmp_path):
    with pytest.raises(FileNotFoundError, match="no-such-icon"):
        diagrams.render_source(_icon_graph(["no-such-icon.svg", "user.svg"]), tmp_path / "bad.png")
def test_console_screenshot(tmp_path):
    con = shots.new_console()
    con.print("[bold red]attack[/] blocked")
    p = shots.console_to_png(con, tmp_path / "s.png", title="test")
    assert _is_png(p)
