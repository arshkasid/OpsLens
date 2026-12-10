"""Retrieval evaluation harness for OpsLens.

Usage:
    python eval/run_eval.py [--modes bm25,vector,hybrid,hybrid_rerank] [--k 5]
                            [--out eval/results] [--gate] [--tune]

See eval/README.md for metric definitions and caveats.
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
import time
from pathlib import Path
from typing import Any, Protocol

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

# ---------------------------------------------------------------------------
# Gate thresholds (used by --gate on the default mode). Edit here.
# ---------------------------------------------------------------------------
GATE_RECALL_AT_5 = 0.85  # answerable questions: expected file in top-5 sources
GATE_MRR = 0.6  # answerable questions: mean reciprocal rank of expected file
GATE_UNANSWERABLE_REFUSAL = 0.7  # unanswerable questions: fraction correctly refused
GATE_FALSE_REFUSAL_MAX = 0.15  # answerable questions: fraction wrongly refused (upper bound)

DEFAULT_MODE = "hybrid_rerank"
ALL_MODES = ["bm25", "vector", "hybrid", "hybrid_rerank"]
# Fallback preference when the default mode cannot load (best first).
FALLBACK_ORDER = ["hybrid", "vector", "bm25"]
CATEGORIES = ["keyword", "paraphrase", "iac", "multi_hop", "unanswerable"]


class Searcher(Protocol):
    def search(self, query: str, k: int = 5) -> list[Any]: ...


# ---------------------------------------------------------------------------
# Pure metric functions
# ---------------------------------------------------------------------------
def load_golden(path: Path) -> list[dict]:
    rows = []
    for line in path.read_text().splitlines():
        if line.strip():
            row = json.loads(line)
            row.setdefault("category", "unanswerable" if row.get("expected") is None else "keyword")
            rows.append(row)
    return rows


def ranked_sources(hits: list[Any]) -> list[str]:
    """Distinct source files in rank order (several chunks of one file count once)."""
    seen: list[str] = []
    for h in hits:
        s = h.chunk.source
        if s not in seen:
            seen.append(s)
    return seen


def score_query(row: dict, hits: list[Any], k: int) -> dict:
    """Per-query outcome. rank is the 1-based rank of the expected file within top-k, or None."""
    sources = ranked_sources(hits)[:k]
    expected = row.get("expected")
    refused = len(hits) == 0
    rank = None
    if expected is not None and expected in sources:
        rank = sources.index(expected) + 1
    return {"expected": expected, "refused": refused, "rank": rank, "sources": sources}


def percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    idx = (len(s) - 1) * p / 100
    lo, hi = math.floor(idx), math.ceil(idx)
    return s[lo] + (s[hi] - s[lo]) * (idx - lo)


def wilson(successes: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """95% Wilson score interval for a proportion."""
    if n == 0:
        return (0.0, 0.0)
    p = successes / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    m = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return ((c - m) / d, (c + m) / d)


def aggregate(results: list[dict], k: int) -> dict:
    """Metrics over a list of per-query outcomes (each has 'expected', 'refused', 'rank')."""
    ans = [r for r in results if r["expected"] is not None]
    unans = [r for r in results if r["expected"] is None]
    out: dict[str, Any] = {"n": len(results), "n_answerable": len(ans), "n_unanswerable": len(unans)}
    if ans:
        r1 = sum(1 for r in ans if r["rank"] == 1)
        rk = sum(1 for r in ans if r["rank"] is not None)
        out["recall@1"] = r1 / len(ans)
        out[f"recall@{k}"] = rk / len(ans)
        out["recall_ci"] = wilson(rk, len(ans))
        out["mrr"] = sum(1 / r["rank"] for r in ans if r["rank"]) / len(ans)
        out["false_refusal"] = sum(1 for r in ans if r["refused"]) / len(ans)
    if unans:
        ok = sum(1 for r in unans if r["refused"])
        out["abstention"] = ok / len(unans)
        out["abstention_ci"] = wilson(ok, len(unans))
    return out


def evaluate(searcher: Searcher, rows: list[dict], k: int) -> dict:
    """Run every golden row through the searcher; return overall + per-category metrics."""
    searcher.search(rows[0]["question"], k=k)  # warm-up: keep lazy init out of the latencies
    results, latencies = [], []
    for row in rows:
        t0 = time.perf_counter()
        hits = searcher.search(row["question"], k=k)
        latencies.append((time.perf_counter() - t0) * 1000)
        res = score_query(row, hits, k)
        res["category"] = row.get("category", "")
        results.append(res)
    cats = sorted({r["category"] for r in results}, key=lambda c: (CATEGORIES + [c]).index(c))
    return {
        "overall": aggregate(results, k),
        "by_category": {c: aggregate([r for r in results if r["category"] == c], k) for c in cats},
        "latency_ms": {
            "p50": percentile(latencies, 50),
            "p95": percentile(latencies, 95),
            "mean": statistics.fmean(latencies) if latencies else 0.0,
        },
    }


# ---------------------------------------------------------------------------
# Gate
# ---------------------------------------------------------------------------
def pick_gate_mode(available: list[str], metrics: dict[str, dict], k: int) -> str | None:
    if DEFAULT_MODE in available:
        return DEFAULT_MODE
    for m in FALLBACK_ORDER:
        if m in available:
            return m
    return None


def gate_failures(overall: dict, k: int) -> list[str]:
    checks = [
        (f"recall@{k}", overall.get(f"recall@{k}"), ">=", GATE_RECALL_AT_5),
        ("mrr", overall.get("mrr"), ">=", GATE_MRR),
        ("unanswerable refusal", overall.get("abstention"), ">=", GATE_UNANSWERABLE_REFUSAL),
        ("false refusal", overall.get("false_refusal"), "<=", GATE_FALSE_REFUSAL_MAX),
    ]
    fails = []
    for name, val, op, thr in checks:
        if val is None:
            fails.append(f"{name}: no data")
        elif (op == ">=" and val < thr) or (op == "<=" and val > thr):
            fails.append(f"{name} = {val:.3f}, required {op} {thr}")
    return fails


# ---------------------------------------------------------------------------
# Threshold tuning
# ---------------------------------------------------------------------------
def _top_score(scored: Any) -> float:
    if hasattr(scored, "signal"):  # opslens.search.Scored: the mode's own abstention signal
        return float(scored.signal)
    if not scored:
        return 0.0
    first = scored[0]
    if isinstance(first, tuple):
        return float(first[-1])
    return float(first.score)


def f1(tp: int, fp: int, fn: int) -> float:
    return 2 * tp / (2 * tp + fp + fn) if (2 * tp + fp + fn) else 0.0


def sweep_thresholds(top_scores: list[float], answerable: list[bool]) -> list[dict]:
    """Try each observed top score as 'answer if top >= t'; report F1 of the answer/refuse decision.

    f1_answer treats 'answer' as positive, f1_refuse treats 'refuse' as positive; the objective
    is their mean (macro F1) so that neither class can be ignored.
    """
    cands = sorted(set(top_scores))
    cands = [cands[0] - 1e-9] + cands if cands else [0.0]
    rows = []
    for t in cands:
        ans_pred = [s >= t for s in top_scores]
        tp = sum(p and a for p, a in zip(ans_pred, answerable))
        fp = sum(p and not a for p, a in zip(ans_pred, answerable))
        fn = sum((not p) and a for p, a in zip(ans_pred, answerable))
        tn = sum((not p) and (not a) for p, a in zip(ans_pred, answerable))
        fa, fr = f1(tp, fp, fn), f1(tn, fn, fp)
        rows.append({"threshold": t, "f1_answer": fa, "f1_refuse": fr, "macro_f1": (fa + fr) / 2,
                     "tp": tp, "fp": fp, "fn": fn, "tn": tn})
    return rows


def tune_mode(searcher: Any, rows: list[dict], k: int) -> dict | None:
    if not hasattr(searcher, "search_scored"):
        return None
    tops = [_top_score(searcher.search_scored(r["question"], k)) for r in rows]
    answerable = [r.get("expected") is not None for r in rows]
    sweep = sweep_thresholds(tops, answerable)
    best = max(sweep, key=lambda r: (r["macro_f1"], r["threshold"]))
    return {"best": best, "n_candidates": len(sweep)}


# ---------------------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------------------
def _pct(v: float | None) -> str:
    return "n/a" if v is None else f"{v:.2f}"


def _row(label: str, m: dict, k: int, lat: str = "") -> str:
    return (f"| {label} | {m['n_answerable']}/{m['n_unanswerable']} | {_pct(m.get('recall@1'))} | "
            f"{_pct(m.get(f'recall@{k}'))} | {_pct(m.get('mrr'))} | {_pct(m.get('abstention'))} | "
            f"{_pct(m.get('false_refusal'))} | {lat} |")


def render_markdown(report: dict, k: int) -> str:
    head = (f"| Mode / category | n (answerable/unanswerable) | recall@1 | recall@{k} | MRR | "
            "abstention | false refusal | latency p50/p95 ms |\n|---|---|---|---|---|---|---|---|")
    lines = [f"# OpsLens retrieval evaluation (k={k})", "", head]
    skipped = []
    for mode, res in report["modes"].items():
        if "skipped" in res:
            skipped.append((mode, res["skipped"]))
            lines.append(f"| **{mode}** | skipped | | | | | | |")
            continue
        lat = f"{res['latency_ms']['p50']:.1f} / {res['latency_ms']['p95']:.1f}"
        lines.append(_row(f"**{mode}** (overall)", res["overall"], k, lat))
        for cat, m in res["by_category"].items():
            lines.append(_row(f"&nbsp;&nbsp;{cat}", m, k))
    lines.append("")
    for mode, why in skipped:
        lines.append(f"- `{mode}` skipped: {why}")
    ci = []
    for mode, res in report["modes"].items():
        if "skipped" in res:
            continue
        o = res["overall"]
        if "recall_ci" in o:
            lo, hi = o["recall_ci"]
            s = f"`{mode}` recall@{k} 95% CI [{lo:.2f}, {hi:.2f}]"
            if "abstention_ci" in o:
                lo, hi = o["abstention_ci"]
                s += f", abstention [{lo:.2f}, {hi:.2f}]"
            ci.append(s)
    lines += ["", ("Caveats: the golden set is small (see n column), so per-category numbers are "
                   "coarse; one question moves a category by 1/n. Wilson 95% intervals (overall):"), ""]
    lines += [f"- {c}" for c in ci]
    lines += ["", ("abstention = correct refusals / unanswerable. false refusal = refusals / answerable. "
                   "Differences between modes of a few points are within noise at this sample size."),
              ""]
    lines += [("Note: the shipped abstention thresholds were tuned on this same golden set, so "
               "abstention and false-refusal figures are in-sample and optimistic."), ""]
    if report.get("gate"):
        g = report["gate"]
        lines.append(f"Gate mode: `{g['mode']}` -> {'PASS' if g['passed'] else 'FAIL'}")
        lines += [f"- {f}" for f in g["failures"]]
        lines.append("")
    if report.get("tune"):
        lines.append("## Abstention threshold tuning (best macro-F1 of answer/refuse decision)")
        lines += ["", "| mode | best threshold | macro F1 | F1 answer | F1 refuse | tp/fp/fn/tn |",
                  "|---|---|---|---|---|---|"]
        for mode, t in report["tune"].items():
            if t is None:
                lines.append(f"| {mode} | search_scored unavailable | | | | |")
                continue
            b = t["best"]
            lines.append(f"| {mode} | {b['threshold']:.4f} | {b['macro_f1']:.3f} | "
                         f"{b['f1_answer']:.3f} | {b['f1_refuse']:.3f} | "
                         f"{b['tp']}/{b['fp']}/{b['fn']}/{b['tn']} |")
        lines += ["", ("Thresholds are fit on the same questions they are scored on, so they are "
                       "optimistic; treat as a calibration hint, not a held-out result."), ""]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--modes", default=",".join(ALL_MODES))
    ap.add_argument("--k", type=int, default=5)
    ap.add_argument("--out", default=str(ROOT / "eval/results"))
    ap.add_argument("--corpus", default=str(ROOT / "data"))
    ap.add_argument("--golden", default=str(ROOT / "eval/golden.jsonl"))
    ap.add_argument("--gate", action="store_true", help="exit 1 if the default mode misses thresholds")
    ap.add_argument("--tune", action="store_true", help="sweep abstention thresholds via search_scored")
    args = ap.parse_args(argv)

    rows = load_golden(Path(args.golden))
    modes = [m.strip() for m in args.modes.split(",") if m.strip()]
    try:
        from opslens.search import build_searcher
    except ImportError as e:
        build_searcher = None
        import_err = f"opslens.search not importable ({e})"

    report: dict[str, Any] = {"k": args.k, "n_questions": len(rows), "modes": {}}
    tune: dict[str, Any] = {}
    for mode in modes:
        if build_searcher is None:
            report["modes"][mode] = {"skipped": import_err}
            continue
        try:
            searcher = build_searcher(Path(args.corpus), mode)
            searcher.search(rows[0]["question"], k=args.k)  # force lazy model loading now
        except Exception as e:  # noqa: BLE001  missing extras, no model download, etc.
            report["modes"][mode] = {"skipped": f"{type(e).__name__}: {e}"}
            continue
        report["modes"][mode] = evaluate(searcher, rows, args.k)
        if args.tune:
            tune[mode] = tune_mode(searcher, rows, args.k)

    if args.tune:
        report["tune"] = tune
    available = [m for m, r in report["modes"].items() if "skipped" not in r]
    exit_code = 0
    if args.gate:
        gm = pick_gate_mode(available, report["modes"], args.k)
        if gm is None:
            report["gate"] = {"mode": None, "passed": False, "failures": ["no mode could be run"]}
            exit_code = 1
        else:
            fails = gate_failures(report["modes"][gm]["overall"], args.k)
            report["gate"] = {"mode": gm, "passed": not fails, "failures": fails}
            exit_code = 1 if fails else 0

    md = render_markdown(report, args.k)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "latest.md").write_text(md)
    (out / "latest.json").write_text(json.dumps(report, indent=2, default=float))
    print(md)
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
