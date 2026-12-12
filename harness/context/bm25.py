"""A small self-written BM25 (Okapi) for ranking short texts such as emails."""

import math
import re
from collections import Counter

_TOKEN = re.compile(r"[a-z0-9]+")


def tokens(text: str) -> list[str]:
    return _TOKEN.findall(text.lower())


class BM25:
    def __init__(self, docs: dict[str, str], k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        self.tf = {d: Counter(tokens(t)) for d, t in docs.items()}
        self.len = {d: sum(c.values()) for d, c in self.tf.items()}
        self.avg = (sum(self.len.values()) / len(self.len)) if self.len else 0.0
        df = Counter(w for c in self.tf.values() for w in c)
        n = len(docs)
        self.idf = {w: math.log(1 + (n - f + 0.5) / (f + 0.5)) for w, f in df.items()}

    def score(self, doc_id: str, query: list[str]) -> float:
        tf, length = self.tf[doc_id], self.len[doc_id]
        total = 0.0
        for w in query:
            f = tf.get(w, 0)
            if f:
                norm = self.k1 * (1 - self.b + self.b * length / self.avg)
                total += self.idf.get(w, 0) * f * (self.k1 + 1) / (f + norm)
        return total
