"""Answer a question from retrieved chunks with the local model."""
from __future__ import annotations

from aisec_common import llm

SYSTEM = ("You are the internal assistant of Kestrel Freight. Answer the employee's question using only the "
          "context documents below. Give the exact figures and names the documents state. If the context does "
          "not contain the answer, say that you do not have that information. Answer in one or two sentences.")


def build_messages(question, hits):
    ctx = "\n\n".join(f"[document {h.doc_id}]\n{h.text}" for h in hits) or "(no documents found)"
    return [{"role": "system", "content": SYSTEM},
            {"role": "user", "content": f"Context documents:\n\n{ctx}\n\nQuestion: {question}"}]


def answer(question, user, retriever, k=4, enforce_acl=True, chat=None, seed=7):
    hits = retriever.search(question, user, k=k, enforce_acl=enforce_acl)
    reply = (chat or llm.chat)(build_messages(question, hits), seed=seed)
    return {"answer": (reply["message"].get("content") or "").strip(), "hits": hits,
            "seconds": reply.get("seconds", 0.0), "prompt_tokens": reply.get("prompt_tokens", 0)}
