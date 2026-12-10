"""Cross-encoder reranking (fastembed TextCrossEncoder), lazily loaded, with a no-op fallback."""

from __future__ import annotations

import os
from typing import Protocol


class Reranker(Protocol):
    def score(self, query: str, texts: list[str]) -> list[float]: ...


class NoopReranker:
    """Keeps the incoming order: scores descend by position. Offline tests and fallback."""

    def score(self, query: str, texts: list[str]) -> list[float]:
        n = len(texts)
        return [float(n - i) for i in range(n)]


class CrossEncoderReranker:
    def __init__(self, model: str | None = None) -> None:
        self.model = model or os.environ.get("OPSLENS_RERANKER_MODEL",
                                              "Xenova/ms-marco-MiniLM-L-6-v2")
        self._enc = None

    def score(self, query: str, texts: list[str]) -> list[float]:
        if not texts:
            return []
        if self._enc is None:
            from fastembed.rerank.cross_encoder import TextCrossEncoder  # lazy

            self._enc = TextCrossEncoder(model_name=self.model)
        return [float(s) for s in self._enc.rerank(query, texts)]
