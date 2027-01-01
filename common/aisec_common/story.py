"""Shared text for the step-by-step diagram pages."""
from __future__ import annotations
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
