"""Draw one recorded case as a step-by-step animation.

Each frame adds one card to the ones before it, so the reader sees the real
text and numbers from a run arrive in the order the defence handled them.
"""
from __future__ import annotations
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from . import anim
from .scrub import scrub
WIDTH = 1000
PAD = 28
TONES = {
    "info": ("#E7F5FF", "#1C7ED6"),
    "bad": ("#FFE3E3", "#E03131"),
    "good": ("#EBFBEE", "#2F9E44"),
    "warn": ("#FFF4E6", "#E8590C"),
    "plain": ("#F1F3F5", "#868E96"),
}
_SANS = ["/System/Library/Fonts/Helvetica.ttc", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
         "/Library/Fonts/Arial.ttf"]
_SANS_BOLD = ["/System/Library/Fonts/Helvetica.ttc", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
              "/Library/Fonts/Arial Bold.ttf"]
_MONO = ["/System/Library/Fonts/Menlo.ttc", "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"]
def _font(paths, size, index=0):
    for p in paths:
        if Path(p).exists():
            try:
                return ImageFont.truetype(p, size, index=index if p.endswith(".ttc") else 0)
            except OSError:
                continue
    return ImageFont.load_default(size)
class _Fonts:
    def __init__(self):
        self.title = _font(_SANS_BOLD, 30, index=1)
        self.sub = _font(_SANS, 20)
        self.label = _font(_SANS_BOLD, 23, index=1)
        self.body = _font(_SANS, 22)
        self.mono = _font(_MONO, 20)
        self.small = _font(_SANS, 18)
def _wrap(text, font, width):
    """Split text into lines that fit width pixels, keeping its own line breaks."""
    out = []
    for para in str(text).split("\n"):
        indent = para[: len(para) - len(para.lstrip(" "))]
        words = para.lstrip(" ").split(" ")
        words[0] = indent + words[0]
        line = ""
        for w in words:
            trial = w if not line else line + " " + w
            if font.getlength(trial) <= width:
                line = trial
                continue
            if line:
                out.append(line)
            while font.getlength(w) > width:
                cut = len(w)
                while cut > 1 and font.getlength(w[:cut]) > width:
                    cut -= 1
                out.append(w[:cut])
                w = w[cut:]
            line = w
        out.append(line)
    return out
def _line_h(font):
    a, d = font.getmetrics()
    return a + d + 6
class _Card:
    """One step: a bold label, then text lines, an optional code box and an optional bar."""
    def __init__(self, step, f):
        self.step, self.f = step, f
        inner = WIDTH - 2 * PAD - 44
        self.label = _wrap(step.get("label", ""), f.label, inner)
        self.text = []
        for t in step.get("text", []) if isinstance(step.get("text", []), list) else [step["text"]]:
            self.text += _wrap(t, f.body, inner)
        self.code = []
        for c in step.get("code", []) if isinstance(step.get("code", []), list) else [step["code"]]:
            self.code += _wrap(c, f.mono, inner - 24)
        self.bar = step.get("bar")
        h = 18 + len(self.label) * _line_h(f.label)
        h += len(self.text) * _line_h(f.body)
        if self.code:
            h += 10 + len(self.code) * _line_h(f.mono) + 14
        if self.bar:
            h += 86
        self.height = h + 14
    def draw(self, d, y, current):
        f = self.f
        fill, edge = TONES[self.step.get("tone", "plain")]
        x0, x1 = PAD, WIDTH - PAD
        d.rounded_rectangle([x0, y, x1, y + self.height], radius=10, fill=fill,
                            outline=edge if current else "#CED4DA", width=4 if current else 1)
        d.rectangle([x0 + 2, y + 8, x0 + 9, y + self.height - 8], fill=edge)
        ink = "#212529" if current else "#495057"
        cy = y + 14
        tx = x0 + 26
        for line in self.label:
            d.text((tx, cy), line, font=f.label, fill=ink)
            cy += _line_h(f.label)
        for line in self.text:
            d.text((tx, cy), line, font=f.body, fill=ink)
            cy += _line_h(f.body)
        if self.code:
            cy += 6
            box_h = len(self.code) * _line_h(f.mono) + 12
            d.rounded_rectangle([tx, cy, x1 - 18, cy + box_h], radius=6, fill="#FFFFFF", outline="#ADB5BD")
            cy += 7
            for line in self.code:
                d.text((tx + 12, cy), line, font=f.mono, fill="#1A1B1E" if current else "#495057")
                cy += _line_h(f.mono)
            cy += 12
        if self.bar:
            self._draw_bar(d, tx, cy + 4, x1 - 24, edge)
    def _draw_bar(self, d, x0, y, x1, edge):
        f, b = self.f, self.bar
        top = float(b.get("max", 1.0))
        scale = lambda v: x0 + (x1 - x0) * max(0.0, min(1.0, float(v) / top))
        d.rectangle([x0, y + 22, x1, y + 50], fill="#FFFFFF", outline="#ADB5BD")
        d.rectangle([x0, y + 22, scale(b["value"]), y + 50], fill=b.get("color", edge))
        d.text((x0, y - 2), b.get("text", ""), font=f.small, fill="#212529")
        for v, name in b.get("marks", []):
            x = scale(v)
            d.line([x, y + 14, x, y + 58], fill="#212529", width=3)
            w = f.small.getlength(name)
            d.text((min(max(x - w / 2, x0), x1 - w), y + 58), name, font=f.small, fill="#212529")
def _visible(cards, steps, upto):
    """The cards on screen after step upto. A step with "replace" takes the place of the card before it."""
    shown = []
    for j in range(upto + 1):
        if steps[j].get("replace") and shown:
            shown[-1] = cards[j]
        else:
            shown.append(cards[j])
    return shown
def render_frames(title, subtitle, steps, source, out_dir):
    """Write one PNG per step and return their paths.
    steps: list of dicts with "label", optional "text" (list of str), "code"
    (list of str, shown in a monospace box), "tone" (info, bad, good, warn,
    plain), "bar" ({"value", "max", "marks": [(value, name)], "text"}) and
    "replace" (True to update the card before it instead of adding one).
    """
    f = _Fonts()
    title, subtitle, source = scrub(title), scrub(subtitle), scrub(source)
    for s in steps:
        s["label"] = scrub(s.get("label", ""))
        for k in ("text", "code"):
            if k in s:
                s[k] = [scrub(str(t)) for t in (s[k] if isinstance(s[k], list) else [s[k]])]
        if s.get("bar"):
            s["bar"]["text"] = scrub(s["bar"].get("text", ""))
    cards = [_Card(s, f) for s in steps]
    head_lines = _wrap(title, f.title, WIDTH - 2 * PAD)
    sub_lines = _wrap(subtitle, f.sub, WIDTH - 2 * PAD)
    foot_lines = _wrap(source, f.small, WIDTH - 2 * PAD - 150)
    head_h = 20 + len(head_lines) * _line_h(f.title) + 12
    sub_h = len(sub_lines) * _line_h(f.sub) + 16
    foot_h = len(foot_lines) * _line_h(f.small) + 24
    shown_per_frame = [_visible(cards, steps, i) for i in range(len(cards))]
    body_h = max(sum(c.height + 14 for c in shown) for shown in shown_per_frame)
    height = head_h + sub_h + body_h + foot_h + 10
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("story_*.png"):
        old.unlink()
    paths = []
    for i, shown in enumerate(shown_per_frame):
        img = Image.new("RGB", (WIDTH, height), "white")
        d = ImageDraw.Draw(img)
        d.rectangle([0, 0, WIDTH, head_h], fill="#212529")
        y = 20
        for line in head_lines:
            d.text((PAD, y), line, font=f.title, fill="#FFFFFF")
            y += _line_h(f.title)
        y = head_h + 10
        for line in sub_lines:
            d.text((PAD, y), line, font=f.sub, fill="#495057")
            y += _line_h(f.sub)
        y = head_h + sub_h
        for card in shown:
            card.draw(d, y, current=(card is cards[i]))
            y += card.height + 14
        fy = height - foot_h + 8
        d.line([PAD, fy - 6, WIDTH - PAD, fy - 6], fill="#DEE2E6", width=1)
        step = f"Step {i + 1} of {len(cards)}"
        d.text((WIDTH - PAD - f.label.getlength(step), fy), step, font=f.label, fill="#1C7ED6")
        for line in foot_lines:
            d.text((PAD, fy), line, font=f.small, fill="#868E96")
            fy += _line_h(f.small)
        p = out_dir / f"story_{i:02d}.png"
        img.save(p)
        paths.append(p)
    return paths
def _reading_ms(step):
    """Long enough to read the newest card: 2.2 s plus about 0.2 s a word."""
    words = sum(len(str(t).split()) for k in ("label", "text", "code")
                for t in (step.get(k) if isinstance(step.get(k), list) else [step.get(k, "")]))
    return int(min(9000, 2200 + 200 * words))
def gif(title, subtitle, steps, source, out_path, frames_dir, last_extra_ms=3000):
    """Render the steps and join them into a looping GIF. The last frame stays longer."""
    frames = render_frames(title, subtitle, steps, source, frames_dir)
    durations = [step.get("ms") or _reading_ms(step) for step in steps]
    durations[-1] += last_extra_ms
    return anim.gif(frames, out_path, max_width=WIDTH, durations=durations)
def run_line(meta, extra=""):
    """One line naming the recorded run: model, temperature, seed and date."""
    parts = []
    if meta.get("model"):
        parts.append(f"model {meta['model']}")
    if "temperature" in meta:
        parts.append(f"temperature {meta['temperature']}")
    if "seed" in meta:
        parts.append(f"seed {meta['seed']}")
    if meta.get("date"):
        parts.append(f"recorded {str(meta['date'])[:10]}")
    line = "Real run: " + ", ".join(parts)
    return line + (f". {extra}" if extra else "")
