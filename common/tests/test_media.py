from aisec_common import anim, charts, diagrams, shots

DOT = """digraph G {
  rankdir=LR; node [shape=box, fontname="Helvetica"];
  user [label="User"]; fw [label="Firewall"]; model [label="Model"];
  user -> fw [label="prompt"]; fw -> model [label="clean prompt"];
}"""


def _is_png(p):
    return p.stat().st_size > 1000 and p.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


def test_diagram_frames_gif_chart(tmp_path):
    (tmp_path / "g.dot").write_text(DOT)
    png = diagrams.render(tmp_path / "g.dot", tmp_path / "g.png")
    assert _is_png(png)
    frames = diagrams.frames(DOT, [{"nodes": ["user"], "caption": "user writes"},
                                   {"edges": [("user", "fw")], "caption": "firewall checks"},
                                   {"nodes": ["model"], "edges": [("fw", "model")], "caption": "model answers"}],
                             out_dir=tmp_path / "frames")
    assert len(frames) == 3 and all(_is_png(f) for f in frames)
    g = anim.gif(frames, tmp_path / "a.gif")
    assert g.read_bytes()[:6] == b"GIF89a"
    c = charts.before_after([{"metric": "leaks", "without": 9, "with": 1}], tmp_path / "c.png")
    assert _is_png(c)


def test_console_screenshot(tmp_path):
    con = shots.new_console()
    con.print("[bold red]attack[/] blocked")
    p = shots.console_to_png(con, tmp_path / "s.png", title="test")
    assert _is_png(p)
