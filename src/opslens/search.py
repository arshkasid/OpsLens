"""Single retrieval entry point: build_searcher(corpus, mode) -> Searcher.

Modes: "bm25", "vector", "hybrid" (BM25 + vector via RRF), "hybrid_rerank" (hybrid, then a
cross-encoder reorders the fused candidates).

Abstention (returning no hits) is decided per mode from a raw signal:
  bm25           top BM25 score          < bm25_min_score
  vector         top cosine similarity   < cosine_threshold
  hybrid         top cosine < cosine_threshold OR top BM25 < bm25_min_score
  hybrid_rerank  top cross-encoder score < rerank_threshold
Thresholds are constructor params, overridable by env OPSLENS_BM25_MIN,
OPSLENS_COSINE_MIN, OPSLENS_RERANK_MIN. Tune them on eval/golden.jsonl: run
`Searcher.search_scored` for every question, then choose the value that separates the
answerable categories (keyword/paraphrase/iac/multi_hop) from `unanswerable`.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from .embeddings import Embedder, EmbeddingCache, make_embedder
from .hybrid import rrf
from .rerank import CrossEncoderReranker, Reranker
from .retrieval import DEFAULT_MIN_SCORE, Hit, Index
from .vector import VectorIndex

MODES = ("bm25", "vector", "hybrid", "hybrid_rerank")
# Calibrated on data/ + eval/golden.jsonl (38 answerable, 10 unanswerable) with
# bge-small-en-v1.5 and ms-marco-MiniLM-L-6-v2: each threshold is the value that refuses
# 60-70% of unanswerable questions while wrongly refusing <=13% of answerable ones. BM25 scores
# depend on corpus size and the models change cosine/rerank scales: re-tune after changes.
DEFAULT_BM25_MIN = DEFAULT_MIN_SCORE
DEFAULT_COSINE_MIN = 0.668
DEFAULT_RERANK_MIN = -7.5
# Hybrid refuses only when BOTH signals are weak (a strong semantic match is not vetoed by
# low lexical overlap, and vice versa). Tuned on eval/golden.jsonl, so in-sample.
DEFAULT_HYBRID_COSINE_MIN = 0.70
DEFAULT_HYBRID_BM25_MIN = 8.0
CANDIDATES = 20


def _env(name: str, default: float) -> float:
    try:
        return float(os.environ[name])
    except (KeyError, ValueError):
        return default


@dataclass
class Scored:
    """Unthresholded result for tuning. `signal` is the value compared with `threshold`."""

    hits: list[Hit]  # ranked, before abstention
    signal: float  # the abstention signal for this mode
    threshold: float
    abstain: bool
    raw: dict[str, float] = field(default_factory=dict)  # bm25_top, cosine_top, rerank_top


class Searcher:
    def __init__(self, index: Index, mode: str = "hybrid_rerank", embedder: Embedder | None = None,
                 reranker: Reranker | None = None, cache_dir: Path | None = None,
                 bm25_min_score: float | None = None, cosine_threshold: float | None = None,
                 rerank_threshold: float | None = None) -> None:
        if mode not in MODES:
            raise ValueError(f"unknown mode {mode!r}; expected one of {MODES}")
        self.mode, self.index = mode, index
        self.bm25_min = _env("OPSLENS_BM25_MIN", DEFAULT_BM25_MIN) if bm25_min_score is None \
            else bm25_min_score
        self.cosine_min = _env("OPSLENS_COSINE_MIN", DEFAULT_COSINE_MIN) \
            if cosine_threshold is None else cosine_threshold
        self.rerank_min = _env("OPSLENS_RERANK_MIN", DEFAULT_RERANK_MIN) \
            if rerank_threshold is None else rerank_threshold
        self.hybrid_cosine_min = cosine_threshold if cosine_threshold is not None else \
            _env("OPSLENS_HYBRID_COSINE_MIN", DEFAULT_HYBRID_COSINE_MIN)
        self.hybrid_bm25_min = bm25_min_score if bm25_min_score is not None else \
            _env("OPSLENS_HYBRID_BM25_MIN", DEFAULT_HYBRID_BM25_MIN)
        self.embedder = embedder
        self.reranker = reranker
        self.cache: EmbeddingCache | None = None
        self.vectors: VectorIndex | None = None
        if mode != "bm25":
            self.embedder = embedder or make_embedder()
            self.cache = EmbeddingCache(self.embedder, cache_dir)
            texts = [c.heading + "\n" + c.text for c in index.chunks]
            self.vectors = VectorIndex(self.cache.embed(texts) if texts else [])
        if mode == "hybrid_rerank":
            self.reranker = reranker or CrossEncoderReranker()

    def _bm25(self, query: str, k: int) -> list[Hit]:
        return self.index.search(query, k=k, min_score=0.0)

    def _vec(self, query: str, k: int) -> list[tuple[int, float]]:
        assert self.vectors is not None and self.embedder is not None
        if not self.vectors.n:
            return []
        return self.vectors.search(self.embedder.embed([query])[0], k)

    def search_scored(self, query: str, k: int = 5) -> Scored:
        """Run the mode's pipeline and return ranked hits plus raw scores, with no abstention
        applied to `hits`; `abstain` says what search() would do."""
        pos = {id(c): i for i, c in enumerate(self.index.chunks)}
        chunks = self.index.chunks
        bm = self._bm25(query, CANDIDATES) if self.mode != "vector" else []
        bm_top = bm[0].score if bm else 0.0
        raw = {"bm25_top": bm_top}
        if self.mode == "bm25":
            return Scored(bm[:k], bm_top, self.bm25_min, bm_top < self.bm25_min, raw)

        vec = self._vec(query, CANDIDATES)
        cos_top = vec[0][1] if vec else 0.0
        raw["cosine_top"] = cos_top
        if self.mode == "vector":
            hits = [Hit(chunks[i], s) for i, s in vec[:k]]
            return Scored(hits, cos_top, self.cosine_min, cos_top < self.cosine_min, raw)

        fused = rrf([[pos[id(h.chunk)] for h in bm], [i for i, _ in vec]])
        if self.mode == "hybrid":
            hits = [Hit(chunks[i], s) for i, s in fused[:k]]
            abstain = cos_top < self.hybrid_cosine_min and bm_top < self.hybrid_bm25_min
            return Scored(hits, max(cos_top, 0.0), self.hybrid_cosine_min, abstain, raw)

        cand = [chunks[i] for i, _ in fused[:CANDIDATES]]
        assert self.reranker is not None
        scores = self.reranker.score(query, [c.heading + "\n" + c.text for c in cand])
        ranked = sorted(zip(cand, scores, strict=True), key=lambda cs: cs[1], reverse=True)
        top = ranked[0][1] if ranked else float("-inf")
        raw["rerank_top"] = top
        hits = [Hit(c, s) for c, s in ranked[:k]]
        return Scored(hits, top, self.rerank_min, top < self.rerank_min, raw)

    def search(self, query: str, k: int = 5) -> list[Hit]:
        r = self.search_scored(query, k)
        if r.abstain:
            return []
        if self.mode == "bm25":
            return [h for h in r.hits if h.score >= self.bm25_min]
        return r.hits


def build_searcher(corpus: Path, mode: str = "hybrid_rerank", embedder: Embedder | None = None,
                   reranker: Reranker | None = None, **kwargs) -> Searcher:
    """Build the index over `corpus` and return a Searcher. kwargs: cache_dir,
    bm25_min_score, cosine_threshold, rerank_threshold."""
    return Searcher(Index.from_dir(Path(corpus)), mode, embedder, reranker, **kwargs)
