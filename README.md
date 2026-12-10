# OpsLens

An [MCP](https://modelcontextprotocol.io) server that answers DevOps questions from your own
runbooks and infrastructure-as-code. Every result carries a `file:line-range` citation, and when
nothing relevant is found the server says so instead of guessing.

Everything runs locally on CPU with free, open models. No API keys, no paid services.

## What it exposes

| Primitive | Name | Purpose |
|---|---|---|
| Tool | `search_docs(query, k)` | Cited chunks from runbooks and IaC; `found=false` when it abstains |
| Tool | `scan_iac_risks(path)` | Heuristic risk scan of Terraform and Bicep (open ingress, public storage, hardcoded secrets, weak TLS, disabled encryption) |
| Resource | `runbook://{name}` | Full text of a runbook |
| Prompt | `incident_triage` | Structured first-response triage |
| Prompt | `review_terraform_change` | Pre-merge IaC review |

All tools are read-only. The server logs one JSON line per call (tool, latency, hit count) to
stderr, never stdout, so it is safe on the stdio transport.

## Retrieval pipeline

1. **Chunking** is structure-aware: Markdown by heading (code fences respected), Terraform and
   Bicep by top-level block. Each chunk keeps its source path and line range for citations.
2. **BM25** with stopword removal and snake_case splitting (`aws_security_group` also matches
   `security` and `group`).
3. **Dense vectors** from `BAAI/bge-small-en-v1.5` (ONNX via `fastembed`, no torch), cached on
   disk by model and content hash so re-indexing only embeds changed chunks.
4. **Reciprocal rank fusion** (k=60) of the BM25 and vector rankings.
5. **Cross-encoder reranking** of the top 20 with `Xenova/ms-marco-MiniLM-L-6-v2`.
6. **Abstention** per mode: the server refuses when the relevant score signal is below a
   threshold, so unanswerable questions return `found=false`.

Modes: `bm25`, `vector`, `hybrid`, `hybrid_rerank` (default when the `ml` extra is installed;
falls back to `bm25` with a logged warning otherwise).

## Evaluation

48 hand-written questions over the bundled corpus (15 runbooks, 13 IaC files, 95 chunks):
38 answerable and 10 unanswerable, across keyword, paraphrase, IaC and multi-hop categories.
k=5, CPU only.

| Mode | recall@1 | recall@5 | MRR | Correct refusals | False refusals | p50 / p95 latency |
|---|---|---|---|---|---|---|
| bm25 | 0.79 | 0.82 | 0.80 | 0.70 | 0.08 | 0.1 / 0.2 ms |
| vector | 0.76 | 0.82 | 0.79 | 0.60 | 0.13 | 4.8 / 9.0 ms |
| hybrid | 0.82 | 0.87 | 0.84 | 0.80 | 0.13 | 4.4 / 7.0 ms |
| **hybrid_rerank** | 0.82 | **0.89** | **0.85** | 0.70 | **0.11** | 349 / 525 ms |

**Read these numbers with care:**

- The set is small. The 95% confidence interval on recall@5 is roughly 0.64 to 0.91 for the first
  three modes and 0.76 to 0.96 for `hybrid_rerank`. Differences of a few points are noise.
- The abstention thresholds were tuned on this same question set, so the refusal columns are
  in-sample and optimistic. The refusal rate is measured on only 10 unanswerable questions.
- Paraphrase questions (low word overlap with the runbook) are the weak spot in every mode:
  recall@5 ranges from 0.33 to 0.75. Keyword and multi-hop questions are at 1.00 in every mode.
- `hybrid_rerank` is the most accurate but about 80 times slower than `hybrid`. Pick `hybrid`
  if latency matters.

Run it yourself:

```bash
pip install -e ".[dev,ml]"
python eval/run_eval.py            # all four modes, writes eval/results/latest.{md,json}
python eval/run_eval.py --gate     # exit non-zero if hybrid_rerank misses the thresholds
python eval/run_eval.py --tune     # sweep abstention thresholds
```

See `eval/README.md` for details. CI runs the gate on every push.

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[ml]"                 # drop [ml] for BM25 only
opslens --corpus data                  # stdio transport
npx @modelcontextprotocol/inspector opslens --corpus data
```

Streamable HTTP (endpoint `/mcp`):

```bash
opslens --corpus data --transport streamable-http --host 127.0.0.1 --port 8000
```

The server has no built-in authentication or TLS. Put a reverse proxy in front before exposing
it beyond localhost (see `docs/CLIENTS.md`).

Docker:

```bash
docker compose up --build              # serves http://127.0.0.1:8000/mcp
```

Client configuration for Claude Desktop, Claude Code and Cursor is in `docs/CLIENTS.md`. Free
deployment notes (Oracle Cloud Always Free via the Terraform in `deploy/`) are in `docs/DEPLOY.md`.
The Docker image has not been built in the sandbox this project was developed in (no Docker
daemon), so treat it as untested until you run the build once.

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `OPSLENS_CORPUS` | `data` | Directory of runbooks (`.md`) and IaC (`.tf`, `.bicep`) |
| `OPSLENS_MODE` | `hybrid_rerank` | `bm25`, `vector`, `hybrid` or `hybrid_rerank` |
| `OPSLENS_EMBEDDER` | `fastembed` | `fastembed`, `ollama` (needs a local Ollama) or `hashing` (offline, tests) |
| `OPSLENS_CACHE_DIR` | `.opslens_cache` | Embedding cache location; must be writable |
| `OPSLENS_BM25_MIN`, `OPSLENS_COSINE_MIN`, `OPSLENS_RERANK_MIN` | 6.0, 0.668, -7.5 | Abstention thresholds for the bm25, vector and rerank modes |
| `OPSLENS_HYBRID_COSINE_MIN`, `OPSLENS_HYBRID_BM25_MIN` | 0.70, 8.0 | `hybrid` refuses only when both signals are below these |
| `OPSLENS_LOG` | `INFO` | Log level |

Thresholds depend on corpus size and on the models. Re-tune with `--tune` after changing either,
and use your own held-out questions rather than the bundled set.

## Use your own corpus

Point `--corpus` at a directory containing your runbooks and Terraform or Bicep files. Write 30 or
more questions about it, including some it cannot answer, and add them to `eval/golden.jsonl`
(`question`, `expected` as a corpus-relative path or `null`, `category`). Then run the evaluation
and tune thresholds on a split you did not use for tuning.

## Known limits

- The IaC scanner is regex-based and heuristic. It is not a substitute for tfsec, checkov or
  similar tools.
- The bundled runbooks and IaC are written examples, not real incident data.
- The Ollama embedder backend is implemented but has not been run.
- No query rewriting, so very short or vague questions retrieve poorly.

## Layout

```
src/opslens/   chunking, retrieval (BM25), embeddings, vector, hybrid (RRF), rerank, search, iac_scan, server
data/          bundled sample runbooks and Terraform/Bicep
eval/          golden questions, evaluation harness, results
tests/         pytest suite (offline; model tests behind -m slow)
deploy/        Terraform for an Oracle Cloud Always Free VM
docs/          client configuration and deployment notes
```
