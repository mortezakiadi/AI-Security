"""Before/after bar chart drawn from results.json summary rows."""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402


def _num(v):
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return float(str(v).rstrip("%"))
    except ValueError:
        return None


def before_after(rows, png_path, title="Without vs with the defence"):
    rows = [r for r in rows if _num(r["without"]) is not None and _num(r["with"]) is not None]
    labels = [r["metric"] for r in rows]
    without = [_num(r["without"]) for r in rows]
    with_ = [_num(r["with"]) for r in rows]
    fig, ax = plt.subplots(figsize=(max(6, 2.2 * len(rows) + 2), 4.5), dpi=150)
    x = range(len(rows))
    bw = 0.38
    b1 = ax.bar([i - bw / 2 for i in x], without, bw, label="without defence", color="#E03131")
    b2 = ax.bar([i + bw / 2 for i in x], with_, bw, label="with defence", color="#2F9E44")
    for bars, vals, raw in ((b1, without, [r["without"] for r in rows]), (b2, with_, [r["with"] for r in rows])):
        for bar, v, r in zip(bars, vals, raw):
            ax.annotate(str(r), (bar.get_x() + bar.get_width() / 2, v), ha="center", va="bottom",
                        fontsize=10, xytext=(0, 3), textcoords="offset points")
    ax.set_xticks(list(x))
    ax.set_xticklabels([_wrap(lbl) for lbl in labels], fontsize=10)
    ax.set_title(title, fontsize=13)
    ax.legend(frameon=False)
    ax.spines[["top", "right"]].set_visible(False)
    top = max(without + with_ + [1])
    ax.set_ylim(0, top * 1.18)
    fig.tight_layout()
    png_path = Path(png_path)
    png_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(png_path)
    plt.close(fig)
    return png_path


def _wrap(text, width=22):
    words, lines, cur = text.split(), [], ""
    for w in words:
        if cur and len(cur) + 1 + len(w) > width:
            lines.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    lines.append(cur)
    return "\n".join(lines)
