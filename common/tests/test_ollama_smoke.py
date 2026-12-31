import pytest

from aisec_common import llm


@pytest.mark.ollama
def test_one_real_call():
    r = llm.chat([{"role": "user", "content": "Reply with the single word: ready"}])
    assert r["message"]["content"].strip()
    assert r["prompt_tokens"] > 0 and r["completion_tokens"] > 0
    meta = llm.model_meta()
    assert meta["model_digest"] and meta["ollama_version"]
