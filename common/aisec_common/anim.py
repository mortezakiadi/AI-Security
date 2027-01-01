"""Build a looping GIF from PNG frames."""
from __future__ import annotations

from pathlib import Path

from PIL import Image


def gif(png_paths, out_path, ms=900, last_ms=2000, max_width=1000, durations=None):
    """durations: optional list of milliseconds, one per frame, instead of ms and last_ms."""
    imgs = [Image.open(p).convert("RGB") for p in png_paths]
    w = max(i.width for i in imgs)
    h = max(i.height for i in imgs)
    canvases = []
    for img in imgs:
        c = Image.new("RGB", (w, h), "white")
        c.paste(img, ((w - img.width) // 2, (h - img.height) // 2))
        if w > max_width:
            c = c.resize((max_width, int(h * max_width / w)), Image.LANCZOS)
        canvases.append(c.quantize(colors=128, method=Image.Quantize.MEDIANCUT))
    if durations is None:
        durations = [ms] * (len(canvases) - 1) + [last_ms]
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvases[0].save(out_path, save_all=True, append_images=canvases[1:], duration=durations,
                     loop=0, optimize=True, disposal=2)
    return out_path
