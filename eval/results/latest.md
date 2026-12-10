# OpsLens retrieval evaluation (k=5)

| Mode / category | n (answerable/unanswerable) | recall@1 | recall@5 | MRR | abstention | false refusal | latency p50/p95 ms |
|---|---|---|---|---|---|---|---|
| **bm25** (overall) | 38/10 | 0.79 | 0.82 | 0.80 | 0.70 | 0.08 | 0.1 / 0.2 |
| &nbsp;&nbsp;keyword | 12/0 | 1.00 | 1.00 | 1.00 | n/a | 0.00 |  |
| &nbsp;&nbsp;paraphrase | 12/0 | 0.50 | 0.50 | 0.50 | n/a | 0.25 |  |
| &nbsp;&nbsp;iac | 10/0 | 0.80 | 0.90 | 0.85 | n/a | 0.00 |  |
| &nbsp;&nbsp;multi_hop | 4/0 | 1.00 | 1.00 | 1.00 | n/a | 0.00 |  |
| &nbsp;&nbsp;unanswerable | 0/10 | n/a | n/a | n/a | 0.70 | n/a |  |
| **vector** (overall) | 38/10 | 0.76 | 0.82 | 0.79 | 0.60 | 0.13 | 4.8 / 9.0 |
| &nbsp;&nbsp;keyword | 12/0 | 0.92 | 1.00 | 0.96 | n/a | 0.00 |  |
| &nbsp;&nbsp;paraphrase | 12/0 | 0.50 | 0.58 | 0.54 | n/a | 0.42 |  |
| &nbsp;&nbsp;iac | 10/0 | 0.80 | 0.80 | 0.80 | n/a | 0.00 |  |
| &nbsp;&nbsp;multi_hop | 4/0 | 1.00 | 1.00 | 1.00 | n/a | 0.00 |  |
| &nbsp;&nbsp;unanswerable | 0/10 | n/a | n/a | n/a | 0.60 | n/a |  |
| **hybrid** (overall) | 38/10 | 0.82 | 0.87 | 0.84 | 0.80 | 0.13 | 4.4 / 7.0 |
| &nbsp;&nbsp;keyword | 12/0 | 1.00 | 1.00 | 1.00 | n/a | 0.00 |  |
| &nbsp;&nbsp;paraphrase | 12/0 | 0.58 | 0.58 | 0.58 | n/a | 0.42 |  |
| &nbsp;&nbsp;iac | 10/0 | 0.80 | 1.00 | 0.88 | n/a | 0.00 |  |
| &nbsp;&nbsp;multi_hop | 4/0 | 1.00 | 1.00 | 1.00 | n/a | 0.00 |  |
| &nbsp;&nbsp;unanswerable | 0/10 | n/a | n/a | n/a | 0.80 | n/a |  |
| **hybrid_rerank** (overall) | 38/10 | 0.82 | 0.89 | 0.85 | 0.70 | 0.11 | 349.1 / 525.3 |
| &nbsp;&nbsp;keyword | 12/0 | 1.00 | 1.00 | 1.00 | n/a | 0.00 |  |
| &nbsp;&nbsp;paraphrase | 12/0 | 0.67 | 0.75 | 0.71 | n/a | 0.25 |  |
| &nbsp;&nbsp;iac | 10/0 | 0.70 | 0.90 | 0.78 | n/a | 0.10 |  |
| &nbsp;&nbsp;multi_hop | 4/0 | 1.00 | 1.00 | 1.00 | n/a | 0.00 |  |
| &nbsp;&nbsp;unanswerable | 0/10 | n/a | n/a | n/a | 0.70 | n/a |  |


Caveats: the golden set is small (see n column), so per-category numbers are coarse; one question moves a category by 1/n. Wilson 95% intervals (overall):

- `bm25` recall@5 95% CI [0.67, 0.91], abstention [0.40, 0.89]
- `vector` recall@5 95% CI [0.67, 0.91], abstention [0.31, 0.83]
- `hybrid` recall@5 95% CI [0.73, 0.94], abstention [0.49, 0.94]
- `hybrid_rerank` recall@5 95% CI [0.76, 0.96], abstention [0.40, 0.89]

abstention = correct refusals / unanswerable. false refusal = refusals / answerable. Differences between modes of a few points are within noise at this sample size.

Note: the shipped abstention thresholds were tuned on this same golden set, so abstention and false-refusal figures are in-sample and optimistic.

Gate mode: `hybrid_rerank` -> PASS
