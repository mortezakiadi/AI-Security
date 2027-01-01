"""Small client for the local Ollama server (http://localhost:11434)."""
from __future__ import annotations

import time

import requests

OLLAMA_URL = "http://localhost:11434"
DEFAULT_MODEL = "qwen2.5:3b"


def chat(messages, tools=None, model=DEFAULT_MODEL, seed=7, temperature=0, timeout=300, num_predict=None):
    """Send one chat request and return the reply with token counts and timing.

    num_predict caps the tokens in the reply. Leave it None for Ollama's default.
    """
    payload = {
        "model": model,
        "messages": messages,
        "stream": False,
        "options": {"temperature": temperature, "seed": seed},
    }
    if num_predict:
        payload["options"]["num_predict"] = num_predict
    if tools:
        payload["tools"] = tools
    start = time.monotonic()
    resp = requests.post(f"{OLLAMA_URL}/api/chat", json=payload, timeout=timeout)
    resp.raise_for_status()
    data = resp.json()
    message = data.get("message", {})
    return {
        "message": message,
        "tool_calls": message.get("tool_calls") or [],
        "prompt_tokens": data.get("prompt_eval_count", 0),
        "completion_tokens": data.get("eval_count", 0),
        "seconds": round(time.monotonic() - start, 3),
    }


def available(timeout=2) -> bool:
    """True when the Ollama server answers."""
    try:
        return requests.get(f"{OLLAMA_URL}/api/tags", timeout=timeout).ok
    except requests.RequestException:
        return False


def model_meta(model=DEFAULT_MODEL) -> dict:
    """Model name, short digest and Ollama version, for results.json."""
    meta = {"model": model, "model_digest": None, "ollama_version": None}
    try:
        for m in requests.get(f"{OLLAMA_URL}/api/tags", timeout=5).json().get("models", []):
            if m.get("name") == model:
                meta["model_digest"] = m.get("digest", "")[:12]
        meta["ollama_version"] = requests.get(f"{OLLAMA_URL}/api/version", timeout=5).json().get("version")
    except requests.RequestException:
        pass
    return meta
