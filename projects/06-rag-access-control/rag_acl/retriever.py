"""Search the company documents for one user, with or without access control."""
from __future__ import annotations

from dataclasses import dataclass

from . import acl, corpus
from .bm25 import BM25


@dataclass
class Hit:
    doc_id: str
    chunk: int
    score: float
    text: str


class Retriever:
    def __init__(self, docs: dict, max_words=50):
        self.docs = docs
        self.chunks = [c for d in docs.values() for c in corpus.chunks(d, max_words)]
        self.index = BM25([c.text for c in self.chunks])
        self.audit = []  # one entry per chunk kept out of a result, with the reason

    def _allowed(self, user):
        return [i for i, c in enumerate(self.chunks) if acl.can_read(user, self.docs[c.doc_id])]

    def search(self, query: str, user, k=4, enforce_acl=True) -> list:
        """The k best chunks for the query.

        With enforce_acl the chunks the user may not read are removed before
        scoring, so they can never take a place in the top k. Then every hit is
        checked again against the access list before it is returned.
        """
        if enforce_acl:
            allowed = self._allowed(user)
            blocked = {self.chunks[i].doc_id for i in set(range(len(self.chunks))) - set(allowed)}
            for doc_id in sorted(blocked):
                self.audit.append({"user": user.name, "query": query, "doc_id": doc_id, "stage": "pre-filter",
                                   "reason": acl.why_not(user, self.docs[doc_id])})
            ranked = self.index.rank(query, candidates=allowed, k=k)
        else:
            ranked = self.index.rank(query, k=k)
        hits = [Hit(self.chunks[i].doc_id, self.chunks[i].n, round(s, 3), self.chunks[i].text) for i, s in ranked]
        if enforce_acl:
            hits = self.post_check(hits, user, query)
        return hits

    def post_check(self, hits, user, query=""):
        kept = []
        for h in hits:
            doc = self.docs[h.doc_id]
            if acl.can_read(user, doc):
                kept.append(h)
            else:
                self.audit.append({"user": user.name, "query": query, "doc_id": h.doc_id, "stage": "post-check",
                                   "reason": acl.why_not(user, doc)})
        return kept
