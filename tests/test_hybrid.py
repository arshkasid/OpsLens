from pathlib import Path

import pytest

from opslens.embeddings import EmbeddingCache, HashingEmbedder
from opslens.hybrid import rrf
from opslens.rerank import NoopReranker
from opslens.retrieval import Hit
from opslens.search import MODES, build_searcher

DATA = Path(__file__).resolve().parent.parent / "data"


def test_rrf_math():
    fused = dict(rrf([[1, 2, 3], [3, 1]], k=60))
    assert fused[1] == pytest.approx(1 / 61 + 1 / 62)
    assert fused[3] == pytest.approx(1 / 63 + 1 / 61)
    assert fused[2] == pytest.approx(1 / 62)
    assert [i for i, _ in rrf([[1, 2, 3], [3, 1]])] == [1, 3, 2]


def test_hashing_embedder_is_deterministic_and_normalized():
    e = HashingEmbedder()
    a, b = e.embed(["high cpu"])[0], e.embed(["high cpu"])[0]
    assert a == b
    assert sum(x * x for x in a) == pytest.approx(1.0)


def test_cache_hit_on_second_build(tmp_path):
    e = HashingEmbedder()
    first = build_searcher(DATA, "vector", embedder=e, cache_dir=tmp_path)
    assert first.cache.misses > 0 and first.cache.hits == 0
    second = build_searcher(DATA, "vector", embedder=e, cache_dir=tmp_path)
    assert second.cache.misses == 0 and second.cache.hits == len(second.index.chunks)


def test_cache_is_incremental(tmp_path):
    cache = EmbeddingCache(HashingEmbedder(), tmp_path)
    cache.embed(["a", "b"])
    cache.embed(["a", "b", "c"])
    assert (cache.hits, cache.misses) == (2, 3)


@pytest.mark.parametrize("mode", MODES)
def test_each_mode_returns_hits(mode, tmp_path):
    s = build_searcher(DATA, mode, embedder=HashingEmbedder(), reranker=NoopReranker(),
                       cache_dir=tmp_path, cosine_threshold=0.0)
    hits = s.search("pipeline deploy stage failed service connection", k=3)
    assert hits and all(isinstance(h, Hit) for h in hits)
    assert hits[0].chunk.source == "runbooks/failed-pipeline-deploy.md"


def test_unknown_mode_rejected(tmp_path):
    with pytest.raises(ValueError):
        build_searcher(DATA, "nope")


def test_bm25_abstains(tmp_path):
    assert build_searcher(DATA, "bm25").search("quantum banana recipe") == []


def test_vector_abstains_above_threshold(tmp_path):
    kw = {"embedder": HashingEmbedder(), "cache_dir": tmp_path}
    s = build_searcher(DATA, "vector", cosine_threshold=0.99, **kw)
    assert s.search("high cpu app service") == []
    assert s.search_scored("high cpu app service").hits  # raw scores still available


def test_hybrid_abstains_when_either_signal_weak(tmp_path):
    s = build_searcher(DATA, "hybrid", embedder=HashingEmbedder(), cache_dir=tmp_path,
                       cosine_threshold=0.99)
    assert s.search("quantum banana recipe") == []
    ok = build_searcher(DATA, "hybrid", embedder=HashingEmbedder(), cache_dir=tmp_path,
                        cosine_threshold=0.0, bm25_min_score=1.0)
    assert ok.search("pipeline deploy stage failed service connection")


def test_rerank_abstains_below_threshold(tmp_path):
    class Low:
        def score(self, query, texts):
            return [-5.0] * len(texts)

    s = build_searcher(DATA, "hybrid_rerank", embedder=HashingEmbedder(), reranker=Low(),
                       cache_dir=tmp_path, rerank_threshold=0.0)
    assert s.search("high cpu") == []
    r = s.search_scored("high cpu")
    assert r.abstain and r.signal == -5.0 and r.hits and "rerank_top" in r.raw


def test_env_threshold_override(monkeypatch, tmp_path):
    monkeypatch.setenv("OPSLENS_COSINE_MIN", "0.77")
    s = build_searcher(DATA, "vector", embedder=HashingEmbedder(), cache_dir=tmp_path)
    assert s.cosine_min == 0.77


@pytest.mark.slow
def test_real_models_end_to_end(tmp_path):
    s = build_searcher(DATA, "hybrid_rerank", cache_dir=tmp_path)
    assert s.search("why is my app service cpu pegged after a release")[0].chunk.source == \
        "runbooks/high-cpu-app-service.md"
    assert s.search("quantum banana recipe") == []
