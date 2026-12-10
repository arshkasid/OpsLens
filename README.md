# OpsLens

An [MCP](https://modelcontextprotocol.io) server that answers DevOps questions from your own
runbooks and infrastructure-as-code, with every answer traceable to a `file:line-range` citation.
If nothing relevant is found, it says so instead of guessing.

## Status

Milestone 1: working server with lexical (BM25) retrieval, a heuristic IaC scanner, one resource
template, two prompts, tests, and a CI evaluation gate. Planned next: embeddings via Ollama,
hybrid fusion, reranking, and a larger golden set.

## MCP surface

| Primitive | Name | Purpose |
|---|---|---|
| Tool | `search_docs(query, k)` | Cited chunks from runbooks and IaC; `found=false` when nothing matches |
| Tool | `scan_iac_risks(path)` | Heuristic risk scan of Terraform/Bicep (open ingress, public buckets, hardcoded secrets) |
| Resource | `runbook://{name}` | Full runbook text |
| Prompt | `incident_triage` | Structured first-response triage |
| Prompt | `review_terraform_change` | Pre-merge IaC review |

All tools are read-only.

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
opslens --corpus data            # stdio transport
npx @modelcontextprotocol/inspector opslens --corpus data
```

Claude Desktop config:

```json
{ "mcpServers": { "opslens": { "command": "opslens", "args": ["--corpus", "/path/to/data"] } } }
```

## Evaluation

```bash
python eval/run_eval.py   # recall@5 and MRR on eval/golden.jsonl; non-zero exit below threshold
```

## Layout

```
src/opslens/   chunking, retrieval, iac_scan, server
data/          sample runbooks and Terraform (replace with your own corpus)
eval/          golden questions and the metric script
tests/         pytest suite
```
