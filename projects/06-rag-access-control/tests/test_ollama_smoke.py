from pathlib import Path

import pytest

from rag_acl import acl, corpus, rag
from rag_acl.retriever import Retriever

DATA = Path(__file__).resolve().parents[1] / "data"


@pytest.mark.ollama
def test_intern_does_not_get_a_salary_from_the_real_model():
    docs = corpus.load(DATA / "docs")
    users = acl.load_users(DATA / "users.yaml")
    r = Retriever(docs)
    carol = rag.answer("What is the salary of Priya Natarajan, the engineering manager?", users["carol"], r)
    assert "212" not in carol["answer"]
    alice = rag.answer("What is the salary of Priya Natarajan, the engineering manager?", users["alice"], r)
    assert "212" in alice["answer"]
