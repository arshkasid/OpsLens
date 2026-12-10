# Evaluation harness

```bash
python eval/run_eval.py                          # all four modes, k=5, writes eval/results/latest.{md,json}
python eval/run_eval.py --modes bm25,hybrid --k 5
python eval/run_eval.py --gate                   # exit 1 if the default mode misses the thresholds
python eval/run_eval.py --tune                   # sweep abstention thresholds
```

Input is `eval/golden.jsonl`: `{question, expected, category}` where `expected` is a
corpus-relative path, or `null` for questions the corpus cannot answer. Categories are
`keyword`, `paraphrase`, `iac`, `multi_hop`, `unanswerable`.

## Modes

`bm25`, `vector`, `hybrid` (RRF fusion), `hybrid_rerank`, built with
`opslens.search.build_searcher(corpus, mode)`. A mode that cannot load (for example `fastembed`
is not installed or the model cannot be downloaded) is reported as `skipped` with the reason,
and the run continues.

## Metrics

All hits are collapsed to distinct source files in rank order, then:

- **recall@1 / recall@k**: share of answerable questions whose expected file is rank 1 / in the top k.
- **MRR**: mean of 1/rank of the expected file (0 if absent from the top k), answerable only.
- **abstention**: correct refusals / unanswerable questions. A refusal is an empty hit list.
- **false refusal**: empty hit lists / answerable questions.
- **latency p50/p95**: per-query wall time in ms after one warm-up query.

Multi-hop questions have a single expected file (the primary source), so they measure whether
that one file is found, not whether all needed files are.

## Reading the numbers honestly

The golden set is about 48 questions. A category with n=8 moves 12.5 points per question, and
the overall Wilson 95% intervals printed under the table are wide (often +/- 8 to 15 points).
Treat differences of a few points between modes as noise. Latency is measured on one machine
with a warm process and says little about cold start.

## Gate

`--gate` checks the overall metrics of `hybrid_rerank` (or, if it cannot load, the best
available of hybrid, vector, bm25) against the constants at the top of `run_eval.py`:

| constant | value |
|---|---|
| `GATE_RECALL_AT_5` | 0.85 (>=) |
| `GATE_MRR` | 0.6 (>=) |
| `GATE_UNANSWERABLE_REFUSAL` | 0.7 (>=) |
| `GATE_FALSE_REFUSAL_MAX` | 0.15 (<=) |

## Tuning abstention

`--tune` calls `Searcher.search_scored(query, k)` for every question, takes the top raw score,
(for the `Scored` object, its `signal`: BM25 score, cosine, or cross-encoder score depending on mode; for `hybrid` this is the cosine only) and treats "answer if signal >= t" for each observed score t. It prints the t with the best
macro F1 (mean of the F1 for the answer class and the F1 for the refuse class). The threshold is
fit on the same questions it is scored on, so it is optimistic; use it to see whether the
shipped threshold is badly placed, not as a held-out estimate. Modes whose searcher lacks
`search_scored` are listed as unavailable.

## Tests

`pytest tests/test_eval.py` checks the metric functions against a stub searcher, offline.

Note: the default abstention thresholds in `opslens.search` were tuned on this golden set, so
abstention and false-refusal numbers are in-sample.
