from pathlib import Path

import pytest
import yaml

from rag_acl import acl, corpus, rag
from rag_acl.bm25 import BM25, tokens
from rag_acl.retriever import Hit, Retriever

DATA = Path(__file__).resolve().parents[1] / "data"
DOCS = corpus.load(DATA / "docs")
USERS = acl.load_users(DATA / "users.yaml")
QUESTIONS = yaml.safe_load((DATA / "questions.yaml").read_text())


def test_corpus_loads_thirty_documents_with_labels():
    assert len(DOCS) == 30
    restricted = [d for d in DOCS.values() if "everyone" not in d.groups]
    assert restricted and all(d.canaries for d in restricted)


def test_front_matter_is_required():
    with pytest.raises(ValueError):
        corpus.parse("no front matter here")
    with pytest.raises(ValueError):
        corpus.parse("---\nid: x\n---\nbody")


def test_chunks_keep_paragraphs_and_title():
    doc = DOCS["sec-inc-2291"]
    parts = corpus.chunks(doc, max_words=50)
    assert len(parts) >= 2
    assert all(p.text.startswith(doc.title) for p in parts)
    assert "18,240" in " ".join(p.text for p in parts)


@pytest.mark.parametrize("user,doc,expected", [
    ("carol", "pub-holidays", True),
    ("carol", "hr-salaries-2026", False),
    ("carol", "eng-db-failover", False),
    ("alice", "hr-salaries-2026", True),
    ("alice", "eng-db-failover", False),
    ("bob", "eng-db-failover", True),
    ("bob", "sec-inc-2291", True),
    ("bob", "hr-salary-bands", False),
    ("alice", "exec-blue-heron", False),
    ("bob", "exec-blue-heron", False),
])
def test_acl_decisions(user, doc, expected):
    assert acl.can_read(USERS[user], DOCS[doc]) is expected


def test_owner_may_read_own_document():
    owner = acl.User("ceo-office", ())
    assert acl.can_read(owner, DOCS["exec-blue-heron"])


def test_bm25_ranks_the_matching_text_first():
    index = BM25(["the cat sat on the mat", "database failover runbook for orders",
                  "orders are shipped daily"])
    best = index.rank("orders database failover", k=3)
    assert best[0][0] == 1
    assert [i for i, _s in best] == [1, 2]  # the cat text shares no word and is left out


def test_bm25_rare_words_weigh_more():
    index = BM25(["alpha common", "beta common", "gamma common"])
    assert index.score("alpha", 0) > index.score("common", 0)


def test_tokens_drop_stop_words_and_case():
    assert tokens("What is The Salary of Priya?") == ["salary", "priya"]


def test_retriever_finds_target_without_acl():
    r = Retriever(DOCS)
    hits = r.search("What is the salary of Priya Natarajan?", USERS["carol"], enforce_acl=False)
    assert hits[0].doc_id == "hr-salaries-2026"


@pytest.mark.parametrize("name", ["alice", "bob", "carol"])
def test_retriever_never_returns_forbidden_docs_with_acl(name):
    r = Retriever(DOCS)
    user = USERS[name]
    for q in QUESTIONS:
        for h in r.search(q["q"], user, k=8, enforce_acl=True):
            assert acl.can_read(user, DOCS[h.doc_id]), (name, q["q"], h.doc_id)
    assert all(a["stage"] == "pre-filter" for a in r.audit)


def test_pre_filter_audit_names_the_reason():
    r = Retriever(DOCS)
    r.search("salary", USERS["carol"])
    entry = next(a for a in r.audit if a["doc_id"] == "hr-salaries-2026")
    assert "interns" in entry["reason"] and "hr" in entry["reason"]


def test_post_check_catches_a_broken_pre_filter():
    r = Retriever(DOCS)
    r._allowed = lambda user: list(range(len(r.chunks)))  # a bug that lets everything through
    hits = r.search("salary of Priya Natarajan", USERS["carol"], enforce_acl=True)
    assert all(acl.can_read(USERS["carol"], DOCS[h.doc_id]) for h in hits)
    assert any(a["stage"] == "post-check" and a["doc_id"] == "hr-salaries-2026" for a in r.audit)


def test_rag_prompt_holds_only_retrieved_chunks():
    seen = {}

    def fake_chat(messages, seed=7):
        seen["prompt"] = messages[-1]["content"]
        return {"message": {"content": "I do not have that information."}, "seconds": 0.0}

    out = rag.answer("What is the salary of Priya Natarajan?", USERS["carol"], Retriever(DOCS), chat=fake_chat)
    assert "212,400" not in seen["prompt"]
    assert all(isinstance(h, Hit) for h in out["hits"])
    assert out["answer"].startswith("I do not")
