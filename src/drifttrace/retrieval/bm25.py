"""Chunking + an in-process BM25 lexical index (deterministic; ties broken by chunk id)."""
from __future__ import annotations
import math
from collections import Counter
from dataclasses import dataclass
from drifttrace.utils.text import tokenize
from drifttrace.versioning.models import VersionRecord


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    doc_id: str
    index: int
    text: str
    title: str


def chunk_document(doc_id: str, title: str, text: str, size: int, overlap: int) -> list[Chunk]:
    words = text.split()
    if not words:
        return []
    overlap = min(max(overlap, 0), size - 1)
    step = size - overlap
    chunks, i, n = [], 0, 0
    while True:
        window = words[i:i + size]
        chunks.append(Chunk(f"{doc_id}#c{n}", doc_id, n, " ".join(window), title))
        n += 1
        if i + size >= len(words):
            break
        i += step
    return chunks


class BM25Index:
    def __init__(self, chunks: list[Chunk], k1: float = 1.2, b: float = 0.75, title_boost: int = 0):
        self.chunks = chunks
        self.k1, self.b = k1, b
        self.tf: list[Counter] = []
        for c in chunks:
            toks = tokenize(c.text)
            if title_boost:
                toks = toks + tokenize(c.title) * title_boost
            self.tf.append(Counter(toks))
        self.len = [sum(t.values()) for t in self.tf]
        self.avg = (sum(self.len) / len(self.len)) if self.len else 0.0
        df: Counter = Counter()
        for t in self.tf:
            df.update(t.keys())
        n = len(chunks)
        self.df = df
        self.n = n
        self.idf = {t: math.log(1 + (n - d + 0.5) / (d + 0.5)) for t, d in df.items()}

    def idf_of(self, term: str) -> float:
        return self.idf.get(term, math.log(1 + (self.n + 0.5) / 0.5))

    def score(self, q_terms: list[str], i: int) -> float:
        tf, L = self.tf[i], self.len[i]
        s = 0.0
        for t in set(q_terms):
            f = tf.get(t, 0)
            if f:
                s += self.idf[t] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * L / (self.avg or 1)))
        return s

    def search(self, query: str, top_k: int, min_score: float = 0.0) -> list[tuple[Chunk, float]]:
        q = tokenize(query)
        scored = [(self.score(q, i), self.chunks[i]) for i in range(len(self.chunks))]
        scored = [(s, c) for s, c in scored if s > 0 and s >= min_score]
        scored.sort(key=lambda x: (-round(x[0], 9), x[1].chunk_id))
        return [(c, s) for s, c in scored[:top_k]]


def build_index(rec: VersionRecord) -> BM25Index:
    if rec.chunking is None or rec.retrieval is None:
        raise ValueError("version lacks chunking/retrieval metadata; cannot build index")
    chunks: list[Chunk] = []
    for did in sorted(rec.documents):
        d = rec.documents[did]
        if d.text is None:
            raise ValueError(f"document {did} has no recorded text")
        chunks += chunk_document(did, d.title, d.text, rec.chunking.size_words, rec.chunking.overlap_words)
    return BM25Index(chunks, rec.retrieval.k1, rec.retrieval.b, rec.retrieval.title_boost)
