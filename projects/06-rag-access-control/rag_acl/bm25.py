"""A small BM25 index in pure Python.

BM25 scores a text against a query from word counts alone: words that appear
often in the text score higher, words that appear in many texts count for less,
and long texts are scaled down so they do not win just by being long.
"""
from __future__ import annotations

import math
import re
from collections import Counter

STOP = set("""a an and are as at be by can do does for from has have how i in is it its
of on or our per the their this to was we what when where which who why will with you your
""".split())


def tokens(text: str) -> list:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return [w for w in words if w not in STOP]


class BM25:
    def __init__(self, texts, k1=1.5, b=0.75):
        self.k1, self.b = k1, b
        self.docs = [Counter(tokens(t)) for t in texts]
        self.lengths = [sum(c.values()) for c in self.docs]
        self.avg = (sum(self.lengths) / len(self.lengths)) if self.lengths else 0.0
        df = Counter()
        for c in self.docs:
            df.update(c.keys())
        n = len(self.docs)
        self.idf = {w: math.log(1 + (n - f + 0.5) / (f + 0.5)) for w, f in df.items()}

    def score(self, query: str, i: int) -> float:
        tf, length = self.docs[i], self.lengths[i]
        s = 0.0
        for w in set(tokens(query)):
            f = tf.get(w, 0)
            if not f:
                continue
            s += self.idf[w] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * length / self.avg))
        return s

    def rank(self, query: str, candidates=None, k=4) -> list:
        """(index, score) for the k best candidates with a score above zero."""
        ids = range(len(self.docs)) if candidates is None else candidates
        scored = [(i, self.score(query, i)) for i in ids]
        scored = [x for x in scored if x[1] > 0]
        scored.sort(key=lambda x: (-x[1], x[0]))
        return scored[:k]
