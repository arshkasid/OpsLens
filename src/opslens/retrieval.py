"""BM25 retrieval over chunks, with an abstention threshold so weak matches are refused."""

# ruff: noqa: SIM905
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from .chunking import Chunk, chunk_file

_TOKEN = re.compile(r"[A-Za-z0-9_]+")
# Calibrated on eval/golden.jsonl (see search.py): refuses 70% of unanswerable questions.
DEFAULT_MIN_SCORE = 6.0
_SUFFIXES = {".md", ".markdown", ".tf", ".bicep"}


STOPWORDS = frozenset(
    "a an and are as at be been but by can could did do does for from had has have how i if in is "
    "it its me my no not of on or our should so that the their them then there these they this "
    "to was we were what when where which who why will with would you your am after before "
    "about into over via get got".split()
)


def tokenize(text: str) -> list[str]:
    """Lowercase word tokens, snake_case parts included, English stopwords removed."""
    tokens: list[str] = []
    for word in _TOKEN.findall(text):
        low = word.lower()
        if low in STOPWORDS:
            continue
        tokens.append(low)
        # split snake_case so "aws_security_group" also matches "security" and "group"
        if "_" in low:
            tokens.extend(p for p in low.split("_") if p)
    return tokens


@dataclass(frozen=True)
class Hit:
    chunk: Chunk
    score: float


class Index:
    def __init__(self, chunks: list[Chunk], k1: float = 1.5, b: float = 0.75) -> None:
        self.chunks = chunks
        self.k1, self.b = k1, b
        self._tf = [Counter(tokenize(c.heading + "\n" + c.text)) for c in chunks]
        self._len = [sum(tf.values()) for tf in self._tf]
        self._avg = (sum(self._len) / len(self._len)) if self._len else 0.0
        df: Counter[str] = Counter()
        for tf in self._tf:
            df.update(tf.keys())
        n = len(chunks)
        self._idf = {t: math.log(1 + (n - d + 0.5) / (d + 0.5)) for t, d in df.items()}

    @classmethod
    def from_dir(cls, root: Path) -> Index:
        root = root.resolve()
        chunks: list[Chunk] = []
        for path in sorted(root.rglob("*")):
            if path.is_file() and path.suffix in _SUFFIXES:
                chunks.extend(chunk_file(root, path))
        return cls(chunks)

    def search(self, query: str, k: int = 5, min_score: float = DEFAULT_MIN_SCORE) -> list[Hit]:
        q = [t for t in tokenize(query) if t in self._idf]
        if not q:
            return []
        hits: list[Hit] = []
        for i, chunk in enumerate(self.chunks):
            tf, dl = self._tf[i], self._len[i]
            score = 0.0
            for t in q:
                f = tf.get(t, 0)
                if f:
                    denom = f + self.k1 * (1 - self.b + self.b * dl / (self._avg or 1))
                    score += self._idf[t] * f * (self.k1 + 1) / denom
            if score >= min_score:
                hits.append(Hit(chunk, score))
        hits.sort(key=lambda h: h.score, reverse=True)
        return hits[:k]
