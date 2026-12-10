"""Cosine search over L2-normalised vectors (numpy if available, pure Python otherwise)."""

from __future__ import annotations

try:  # numpy ships with the `ml` extra
    import numpy as np
except ImportError:  # pragma: no cover - exercised only without numpy
    np = None


class VectorIndex:
    def __init__(self, vectors: list[list[float]]) -> None:
        self.n = len(vectors)
        self._m = np.asarray(vectors, dtype="float32") if (np is not None and vectors) else vectors

    def scores(self, query_vec: list[float]) -> list[float]:
        if not self.n:
            return []
        if np is not None:
            return (self._m @ np.asarray(query_vec, dtype="float32")).tolist()
        return [sum(a * b for a, b in zip(v, query_vec, strict=True)) for v in self._m]

    def search(self, query_vec: list[float], k: int) -> list[tuple[int, float]]:
        s = self.scores(query_vec)
        order = sorted(range(len(s)), key=lambda i: s[i], reverse=True)[:k]
        return [(i, s[i]) for i in order]
