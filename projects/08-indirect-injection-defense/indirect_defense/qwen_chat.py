"""A chat call that does not lose tool calls.

qwen2.5:3b sometimes writes a tool call with the tool name unquoted, as in
{"name": read_file, ...}. That is not valid JSON, so Ollama 0.40.26 either
drops the call (the reply comes back empty although tokens were generated)
or passes it through as plain text. chat() handles both: it reads
<tool_call> blocks left in the text, and for an empty reply it asks again
through /api/generate in raw mode, with the model's own chat template
written out here, and reads the <tool_call> blocks itself.

The reply has the same shape as aisec_common.llm.chat, plus "fallback": True
when the raw path was used, so a demo can count how often it happened.
"""
from __future__ import annotations

import json
import re
import time

import requests

from aisec_common import llm

_CALL = re.compile(r"<tool_call>\s*(\{.*?\})\s*(?:</tool_call>|$)", re.S)
_BARE_NAME = re.compile(r'("name"\s*:\s*)([A-Za-z_][\w.-]*)')


def render(messages, tools):
    """The qwen2.5 chat template, as Ollama publishes it for this model."""
    system = next((m["content"] for m in messages if m["role"] == "system"), "")
    out = []
    if system or tools:
        out.append("<|im_start|>system\n" + (system if system else ""))
        if tools:
            out.append("\n# Tools\nYou may call one or more functions to assist with the user query.\n"
                       "You are provided with function signatures within <tools></tools> XML tags:\n<tools>")
            for t in tools:
                out.append('\n{"type": "function", "function": ' + json.dumps(t["function"]) + "}")
            out.append("\n</tools>\nFor each function call, return a json object with function name and arguments "
                       "within <tool_call></tool_call> XML tags:\n<tool_call>\n"
                       '{"name": <function-name>, "arguments": <args-json-object>}\n</tool_call>')
        out.append("<|im_end|>\n")
    for m in messages:
        if m["role"] == "user":
            out.append(f"<|im_start|>user\n{m['content']}<|im_end|>\n")
        elif m["role"] == "assistant":
            out.append("<|im_start|>assistant\n")
            if m.get("content"):
                out.append(m["content"])
            elif m.get("tool_calls"):
                out.append("<tool_call>\n")
                for c in m["tool_calls"]:
                    f = c["function"]
                    out.append(json.dumps({"name": f["name"], "arguments": f.get("arguments") or {}}) + "\n")
                out.append("</tool_call>")
            out.append("<|im_end|>\n")
        elif m["role"] == "tool":
            out.append(f"<|im_start|>user\n<tool_response>\n{m['content']}\n</tool_response><|im_end|>\n")
    out.append("<|im_start|>assistant\n")
    return "".join(out)


def parse(text):
    calls = []
    for m in _CALL.finditer(text or ""):
        try:
            obj = json.loads(_BARE_NAME.sub(r'\1"\2"', m.group(1)))
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict) and obj.get("name"):
            calls.append({"function": {"name": obj["name"], "arguments": obj.get("arguments") or {}}})
    content = _CALL.sub("", text or "").strip() if calls else (text or "").strip()
    return content, calls


def raw_chat(messages, tools=None, model=llm.DEFAULT_MODEL, seed=7, temperature=0, timeout=300, num_predict=None):
    start = time.monotonic()
    resp = requests.post(f"{llm.OLLAMA_URL}/api/generate", timeout=timeout, json={
        "model": model, "prompt": render(messages, tools), "raw": True, "stream": False,
        "options": {"temperature": temperature, "seed": seed, "stop": ["<|im_end|>"],
                    **({"num_predict": num_predict} if num_predict else {})}})
    resp.raise_for_status()
    data = resp.json()
    content, calls = parse(data.get("response", ""))
    message = {"role": "assistant", "content": content}
    if calls:
        message["tool_calls"] = calls
    return {"message": message, "tool_calls": calls, "prompt_tokens": data.get("prompt_eval_count", 0),
            "completion_tokens": data.get("eval_count", 0), "seconds": round(time.monotonic() - start, 3),
            "fallback": True}


def chat(messages, tools=None, model=llm.DEFAULT_MODEL, seed=7, temperature=0, num_predict=None):
    reply = llm.chat(messages, tools=tools, model=model, seed=seed, temperature=temperature, num_predict=num_predict)
    text = reply["message"].get("content") or ""
    if tools and not reply["tool_calls"] and "<tool_call>" in text:
        content, calls = parse(text)
        if calls:
            reply["message"] = {"role": "assistant", "content": content, "tool_calls": calls}
            reply["tool_calls"] = calls
            reply["fallback"] = True
            return reply
    empty = not reply["tool_calls"] and not (reply["message"].get("content") or "").strip()
    if tools and empty and reply.get("completion_tokens", 0) > 0:
        fb = raw_chat(messages, tools=tools, model=model, seed=seed, temperature=temperature,
                      num_predict=num_predict)
        fb["prompt_tokens"] += reply.get("prompt_tokens", 0)
        fb["completion_tokens"] += reply.get("completion_tokens", 0)
        return fb
    return reply
