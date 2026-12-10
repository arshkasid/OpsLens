"""Compute recall@k and MRR on eval/golden.jsonl. Exit non-zero if below thresholds (CI gate)."""

import json
import sys
from pathlib import Path

from opslens.retrieval import Index

ROOT = Path(__file__).resolve().parent.parent
K, MIN_RECALL = 5, 0.8


def main() -> int:
    index = Index.from_dir(ROOT / "data")
    rows = [json.loads(line) for line in (ROOT / "eval/golden.jsonl").read_text().splitlines() if line]
    hits_at_k, rr = 0, 0.0
    for row in rows:
        sources = [h.chunk.source for h in index.search(row["question"], k=K)]
        if row["expected"] in sources:
            hits_at_k += 1
            rr += 1 / (sources.index(row["expected"]) + 1)
    recall, mrr = hits_at_k / len(rows), rr / len(rows)
    print(f"questions={len(rows)} recall@{K}={recall:.2f} mrr={mrr:.2f}")
    return 0 if recall >= MIN_RECALL else 1


if __name__ == "__main__":
    sys.exit(main())
