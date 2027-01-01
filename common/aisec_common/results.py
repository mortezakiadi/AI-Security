"""Write results/results.json and the before/after logs for a project."""
from __future__ import annotations

import datetime as _dt
import json
import sys
from pathlib import Path

from . import llm
from .scrub import scrub

REPO_ROOT = Path(__file__).resolve().parents[2]


def _command_line():
    argv = list(sys.argv)
    if argv:
        try:
            argv[0] = str(Path(argv[0]).resolve().relative_to(REPO_ROOT))
        except ValueError:
            argv[0] = Path(argv[0]).name
    return "python " + " ".join(argv)


def build_meta(extra=None, seed=7, temperature=0, model=llm.DEFAULT_MODEL, with_model=True):
    meta = llm.model_meta(model) if with_model else {}
    meta.update({
        "seed": seed,
        "temperature": temperature,
        "date": _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat(),
        "command": _command_line(),
    })
    meta.update(extra or {})
    return meta


def write(project_dir, meta, summary_rows, headline, details=None, before_text="", after_text="", columns=None):
    """columns: optional [[key, title], ...] when a table needs more than the
    default "without" and "with" columns. The rows must then hold those keys."""
    out = Path(project_dir) / "results"
    out.mkdir(parents=True, exist_ok=True)
    full_meta = build_meta(extra=meta or {}, seed=(meta or {}).get("seed", 7),
                           temperature=(meta or {}).get("temperature", 0),
                           with_model=(meta or {}).get("with_model", True))
    full_meta.pop("with_model", None)
    keys = [c[0] for c in columns] if columns else ["without", "with"]
    data = {
        "meta": full_meta,
        "summary_rows": [{"metric": r["metric"], **{k: r[k] for k in keys}} for r in summary_rows],
        "headline": headline,
        "details": details or {},
    }
    if columns:
        data["columns"] = [list(c) for c in columns]
    text = scrub(json.dumps(data, indent=2, ensure_ascii=False, default=str))
    (out / "results.json").write_text(text + "\n", encoding="utf-8")
    (out / "before.log").write_text(scrub(before_text), encoding="utf-8")
    (out / "after.log").write_text(scrub(after_text), encoding="utf-8")
    return json.loads(text)
