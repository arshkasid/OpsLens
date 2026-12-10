"""Offline unit tests for the eval metric functions, using a stub searcher."""

import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace

spec = importlib.util.spec_from_file_location(
    "run_eval", Path(__file__).resolve().parent.parent / "eval" / "run_eval.py"
)
ev = importlib.util.module_from_spec(spec)
sys.modules["run_eval"] = ev
spec.loader.exec_module(ev)


def hit(source, score=1.0):
    return SimpleNamespace(chunk=SimpleNamespace(source=source), score=score)


class Stub:
    def __init__(self, table):
        self.table = table

    def search(self, query, k=5):
        return self.table.get(query, [])[:k]

    def search_scored(self, query, k=5):
        return self.table.get(query, [])[:k]


ROWS = [
    {"question": "a", "expected": "x.md", "category": "keyword"},
    {"question": "b", "expected": "y.md", "category": "keyword"},
    {"question": "c", "expected": "z.md", "category": "iac"},
    {"question": "d", "expected": "w.md", "category": "iac"},
    {"question": "u1", "expected": None, "category": "unanswerable"},
    {"question": "u2", "expected": None, "category": "unanswerable"},
]
TABLE = {
    "a": [hit("x.md", 9)],  # rank 1
    "b": [hit("q.md"), hit("y.md")],  # rank 2
    "c": [hit("q.md"), hit("r.md")],  # miss, not refused
    "d": [],  # false refusal
    "u1": [],  # correct refusal
    "u2": [hit("q.md", 2)],  # should have refused
}


def test_ranked_sources_dedupes():
    assert ev.ranked_sources([hit("a"), hit("a"), hit("b")]) == ["a", "b"]


def test_metrics():
    res = ev.evaluate(Stub(TABLE), ROWS, 5)
    o = res["overall"]
    assert o["n_answerable"] == 4 and o["n_unanswerable"] == 2
    assert o["recall@1"] == 0.25
    assert o["recall@5"] == 0.5
    assert abs(o["mrr"] - (1 + 0.5) / 4) < 1e-9
    assert o["false_refusal"] == 0.25
    assert o["abstention"] == 0.5
    assert res["by_category"]["keyword"]["recall@1"] == 0.5
    assert res["by_category"]["unanswerable"]["abstention"] == 0.5
    assert res["latency_ms"]["p95"] >= res["latency_ms"]["p50"] >= 0


def test_k_limits_rank():
    r = ev.score_query(ROWS[1], [hit("q.md"), hit("y.md")], k=1)
    assert r["rank"] is None


def test_percentile_and_wilson():
    assert ev.percentile([1, 2, 3, 4, 5], 50) == 3
    assert ev.percentile([], 95) == 0.0
    lo, hi = ev.wilson(5, 10)
    assert lo < 0.5 < hi
    assert ev.wilson(0, 0) == (0.0, 0.0)


def test_gate_failures():
    good = {"recall@5": 0.9, "mrr": 0.7, "abstention": 0.8, "false_refusal": 0.1}
    assert ev.gate_failures(good, 5) == []
    bad = dict(good, mrr=0.2, false_refusal=0.5)
    assert len(ev.gate_failures(bad, 5)) == 2


def test_pick_gate_mode_fallback():
    assert ev.pick_gate_mode(["bm25", "hybrid_rerank"], {}, 5) == "hybrid_rerank"
    assert ev.pick_gate_mode(["bm25", "hybrid"], {}, 5) == "hybrid"
    assert ev.pick_gate_mode([], {}, 5) is None


def test_threshold_sweep_finds_separating_threshold():
    tops = [9, 8, 7, 1, 2, 3]
    answerable = [True, True, True, False, False, False]
    rows = ev.sweep_thresholds(tops, answerable)
    best = max(rows, key=lambda r: r["macro_f1"])
    assert best["macro_f1"] == 1.0 and 3 < best["threshold"] <= 7


def test_tune_mode_uses_search_scored():
    t = ev.tune_mode(Stub(TABLE), ROWS, 5)
    assert t is not None and 0 <= t["best"]["macro_f1"] <= 1
    assert ev.tune_mode(object(), ROWS, 5) is None
