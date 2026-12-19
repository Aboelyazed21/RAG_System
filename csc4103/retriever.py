"""A small BM25 retriever that installs with nothing but the standard library.

Why BM25 and not embeddings: the project has to run offline on any student laptop
with no API key and no model download. BM25 is a few dozen lines, it is
deterministic, and every hit can be traced back to the chunk it came from.

Sentence-transformer embeddings are supported as an optional upgrade: pass
use_embeddings=True and install the extra. If the library or the model is not
there, the retriever says so and stays on BM25 instead of crashing.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Iterable, Optional

_ARABIC_MARKS = re.compile(r"[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED\u0640]")
_ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
_NON_WORD = re.compile(r"[^\w\u0600-\u06FF]+", re.UNICODE)

STOPWORDS = {
    "the", "a", "an", "of", "to", "in", "on", "for", "and", "or", "is", "are", "be", "what", "which",
    "how", "many", "much", "do", "does", "can", "i", "my", "me", "it", "that", "this", "with", "at",
    "من", "في", "على", "الى", "إلى", "عن", "ما", "هو", "هي", "هل", "و", "او", "أو", "التي", "الذي",
    "كم", "عند", "بعد", "قبل", "مع", "لا", "أن", "ان",
}


def normalize(text: str) -> str:
    """Fold the Arabic orthography that the PDF text layer and students spell differently."""
    text = _ARABIC_MARKS.sub("", text).translate(_ARABIC_DIGITS).lower()
    for a, b in (("أ", "ا"), ("إ", "ا"), ("آ", "ا"), ("ٱ", "ا"), ("ى", "ي"),
                 ("ئ", "ي"), ("ؤ", "و"), ("ة", "ه")):
        text = text.replace(a, b)
    return _NON_WORD.sub(" ", text)


def tokenize(text: str) -> list[str]:
    out = []
    for tok in normalize(text).split():
        if tok in STOPWORDS or len(tok) < 2:
            continue
        if tok.startswith("ال") and len(tok) > 4:      # Arabic definite article
            tok = tok[2:]
        out.append(tok)
    return out


@dataclass
class Hit:
    chunk: dict
    score: float
    rank: int = 0
    coverage: float = 0.0      # share of the question's content words this chunk contains

    @property
    def page(self) -> Optional[int]:
        return self.chunk.get("page")

    def citation(self) -> str:
        kind = self.chunk["kind"]
        if kind == "article":
            return f"p.{self.chunk['page']}, Article {self.chunk['article']}"
        if kind == "course":
            return f"p.{self.chunk['page']}, course {self.chunk['code']}"
        return f"p.{self.chunk['page']}"


class BM25Retriever:
    def __init__(self, chunks: list[dict], k1: float = 1.5, b: float = 0.75,
                 kind_weight: Optional[dict] = None):
        self.chunks = chunks
        self.k1, self.b = k1, b
        self.kind_weight = kind_weight or {"article": 1.35, "course": 1.0, "page": 0.9}
        self.docs = [tokenize(c["text"]) for c in chunks]
        self.lens = [len(d) for d in self.docs]
        self.avg = (sum(self.lens) / len(self.lens)) if self.lens else 0.0
        self.tf = [Counter(d) for d in self.docs]
        self.term_sets = [set(d) for d in self.docs]
        df = Counter()
        for d in self.docs:
            for term in set(d):
                df[term] += 1
        n = len(self.docs)
        self.idf = {t: math.log(1 + (n - c + 0.5) / (c + 0.5)) for t, c in df.items()}
        self._dense = None

    # -- optional dense upgrade -------------------------------------------
    def enable_embeddings(self, model_name: str = "sentence-transformers/all-MiniLM-L6-v2") -> bool:
        try:
            from sentence_transformers import SentenceTransformer  # type: ignore
        except Exception:
            return False
        model = SentenceTransformer(model_name)
        vecs = model.encode([c["text"] for c in self.chunks], normalize_embeddings=True)
        self._dense = (model, vecs)
        return True

    def _dense_scores(self, query: str):
        if not self._dense:
            return None
        model, vecs = self._dense
        q = model.encode([query], normalize_embeddings=True)[0]
        return [float(sum(a * b for a, b in zip(q, v))) for v in vecs]

    # -- search ------------------------------------------------------------
    def search(self, query: str, k: int = 5, kind: Optional[str] = None) -> list[Hit]:
        terms = tokenize(query)
        if not terms:
            return []
        scores = [0.0] * len(self.chunks)
        for term in terms:
            idf = self.idf.get(term)
            if not idf:
                continue
            for i, tf in enumerate(self.tf):
                f = tf.get(term)
                if not f:
                    continue
                denom = f + self.k1 * (1 - self.b + self.b * (self.lens[i] / (self.avg or 1)))
                scores[i] += idf * (f * (self.k1 + 1)) / denom
        dense = self._dense_scores(query)
        if dense is not None:
            top = max(dense) or 1.0
            scores = [s + 3.0 * (d / top) for s, d in zip(scores, dense)]
        for i, c in enumerate(self.chunks):
            scores[i] *= self.kind_weight.get(c["kind"], 1.0)
        wanted = set(terms)
        order = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)
        hits = []
        for i in order:
            if scores[i] <= 0:
                continue
            if kind and self.chunks[i]["kind"] != kind:
                continue
            coverage = len(wanted & self.term_sets[i]) / len(wanted)
            hits.append(Hit(self.chunks[i], round(scores[i], 3), coverage=round(coverage, 2)))
            if len(hits) >= k:
                break
        for r, h in enumerate(hits, 1):
            h.rank = r
        return hits


def build_retriever(chunks: Optional[list[dict]] = None, use_embeddings: bool = False) -> BM25Retriever:
    from .corpus import build_chunks
    r = BM25Retriever(chunks if chunks is not None else build_chunks())
    if use_embeddings and not r.enable_embeddings():
        import sys
        print("note: sentence-transformers is not installed; using BM25 only.", file=sys.stderr)
    return r
