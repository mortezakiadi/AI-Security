"""Turn a recorded rich console into a PNG screenshot with headless Chrome."""
from __future__ import annotations

import re
import tempfile
from pathlib import Path

from rich.console import Console

from .scrub import scrub


def new_console(width=110) -> Console:
    return Console(record=True, width=width, force_terminal=True, color_system="truecolor")


def svg_to_png(svg: str, png_path, scale=2):
    from playwright.sync_api import sync_playwright

    m = re.search(r'viewBox="0 0 ([\d.]+) ([\d.]+)"', svg)
    width, height = (float(m.group(1)), float(m.group(2))) if m else (1400.0, 900.0)
    html = ("<html><body style='margin:0;background:#ffffff'>"
            f"<div style='width:{width}px;height:{height}px'>{svg}</div></body></html>")
    png_path = Path(png_path)
    png_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        page_file = Path(tmp) / "shot.html"
        page_file.write_text(html, encoding="utf-8")
        with sync_playwright() as p:
            browser = p.chromium.launch(channel="chrome")
            page = browser.new_page(viewport={"width": int(width) + 2, "height": int(height) + 2},
                                    device_scale_factor=scale)
            page.goto(page_file.as_uri())
            page.wait_for_timeout(200)
            page.screenshot(path=str(png_path), clip={"x": 0, "y": 0, "width": width, "height": height})
            browser.close()
    return png_path


def _scrub_record(console: Console):
    """Scrub the recorded output line by line.

    rich splits one path over several styled segments, so scrubbing the SVG
    afterwards would leave gaps. A line whose text changes is replaced by one
    segment in the style of its first segment.
    """
    from rich.segment import Segment

    with console._record_buffer_lock:
        out, line = [], []

        def flush():
            plain = "".join(seg.text for seg in line)
            clean = scrub(plain)
            if clean == plain:
                out.extend(line)
            else:
                style = next((seg.style for seg in line if seg.text.strip()), None)
                out.append(Segment(clean, style))
            line.clear()

        for seg in console._record_buffer:
            parts = seg.text.split("\n")
            for i, part in enumerate(parts):
                if part:
                    line.append(Segment(part, seg.style, seg.control))
                if i < len(parts) - 1:
                    flush()
                    out.append(Segment("\n"))
        flush()
        console._record_buffer[:] = out


def console_to_png(console: Console, png_path, title="AI-Security demo"):
    _scrub_record(console)
    svg = scrub(console.export_svg(title=title, clear=False))
    return svg_to_png(svg, png_path)
