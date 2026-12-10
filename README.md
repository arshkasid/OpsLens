# OpsLens

**An MCP server that lets an AI assistant answer DevOps questions from your own runbooks and
infrastructure code, with a citation for every answer.**

Ask "why is my pipeline failing at the deploy stage?" and the assistant searches your real runbooks
and Terraform files, then answers from what it finds, pointing to `file:line-range`. If your files
don't cover the question, OpsLens says so instead of letting the assistant guess.

It runs entirely on your machine, on CPU, with free open-source models. No API keys, no paid
services, no data leaves your computer.

---

## Contents

1. [What it is](#what-it-is)
2. [How it works](#how-it-works)
3. [Install](#install)
4. [Use it](#use-it)
5. [Use your own docs](#use-your-own-docs)
6. [How well does it work](#how-well-does-it-work)
7. [Configuration](#configuration)
8. [Docker and deployment](#docker-and-deployment)
9. [Troubleshooting](#troubleshooting)
10. [Known limits](#known-limits)
11. [Project layout and development](#project-layout-and-development)

---

## What it is

Most AI assistants know nothing about your team's runbooks. When you ask about an outage they
answer from general knowledge, and sometimes invent steps that sound right but are wrong.

OpsLens fixes that by giving the assistant a tool that searches *your* documents. It uses
**MCP** (Model Context Protocol), an open standard for plugging tools into AI clients such as
Claude Desktop, Claude Code and Cursor. Any MCP client can use OpsLens with no custom code.

**What the assistant gets:**

| Type | Name | What it does |
|---|---|---|
| Tool | `search_docs(query, k)` | Finds the most relevant runbook and IaC sections. Returns cited text, or `found=false` when nothing matches. |
| Tool | `scan_iac_risks(path)` | Scans Terraform and Bicep files for risky settings: ports open to the internet, public storage, hardcoded secrets, weak TLS, disabled encryption. |
| Resource | `runbook://{name}` | Returns the full text of one runbook. |
| Prompt | `incident_triage` | A ready-made template for first-response triage. |
| Prompt | `review_terraform_change` | A ready-made template for reviewing a Terraform change before merge. |

All tools are read-only. Nothing in OpsLens changes your files or your infrastructure.

**Example.** You ask your assistant: *"Our nightly infrastructure preview shows changes nobody
committed."* The assistant calls `search_docs` and gets back:

```
runbooks/terraform-drift.md:1-6          (Symptoms)
runbooks/terraform-drift.md:7-18         (Diagnosis)
runbooks/terraform-state-lock.md:7-16    (Diagnosis)
```

The first two are the right runbook; the third is a looser match. The assistant answers using
those sections and tells you which file and lines it used. Ask about
something your docs don't cover, such as Kafka consumer lag, and the tool returns `found=false`.

## How it works

```
 your runbooks (.md)  ──┐
 your Terraform/Bicep ──┴─►  split into chunks (by heading / by resource block)
                                   │
                  ┌────────────────┴────────────────┐
                  ▼                                  ▼
          keyword search (BM25)           meaning-based search (embeddings)
                  └────────────────┬────────────────┘
                                   ▼
                  merge the two rankings (reciprocal rank fusion)
                                   ▼
                  rerank the top 20 with a cross-encoder model
                                   ▼
              refuse if the best score is too low, else return cited chunks
```

1. **Chunking** keeps structure: Markdown is split by heading (code blocks stay intact) and
   Terraform and Bicep by top-level block. Every chunk remembers its file and line range, which is
   where the citations come from.
2. **Keyword search (BM25)** is fast and good at exact terms like `OOMKilled` or `aws_security_group`.
3. **Meaning-based search** uses the `BAAI/bge-small-en-v1.5` embedding model, so "storage is
   completely filled up" can find a runbook titled "Disk full on a Linux VM" even though few words match.
4. **Fusion and reranking** combine both rankings and re-score the best candidates with the
   `Xenova/ms-marco-MiniLM-L-6-v2` cross-encoder for better ordering.
5. **Abstention** means each mode has a score threshold. Below it, the server returns `found=false`.

You can pick a mode that trades accuracy for speed: `bm25`, `vector`, `hybrid` or
`hybrid_rerank`. See [How well does it work](#how-well-does-it-work).

## Install

**Requirements:** Python 3.11 or newer, about 400 MB of free disk space, and an internet connection
for the first run (it downloads two small models, about 150 MB total). No GPU needed.

```bash
# 1. Get the code
git clone https://github.com/arshkasid/OpsLens.git
cd OpsLens

# 2. Create an isolated environment
python3 -m venv .venv
source .venv/bin/activate          # Windows PowerShell: .venv\Scripts\Activate.ps1

# 3. Install with the machine-learning extras (recommended)
pip install -e ".[ml]"

# 4. Check it works
opslens --help
```

**Keyword-only install.** If you don't want the model downloads, run `pip install -e .` instead.
OpsLens then uses BM25 keyword search only. It still works and is very fast, but it is weaker on
paraphrased questions.

**For development** (tests and linting): `pip install -e ".[dev,ml]"`.

## Use it

OpsLens is a server. You connect an MCP client to it, then ask your questions in that client.

### Step 1: try it with the MCP Inspector (optional)

The Inspector is a small web UI for poking at an MCP server, useful to confirm everything works
before wiring up an assistant. It needs Node.js.

```bash
npx @modelcontextprotocol/inspector opslens --corpus data
```

Open the URL it prints, click **Tools**, choose `search_docs`, and try the query
`terraform state lock stuck`.

### Step 2: connect your AI client

Use the absolute path to the `opslens` program inside your virtual environment. Find it with
`which opslens` (macOS and Linux) or `where opslens` (Windows) while the environment is active.

**Claude Code**

```bash
claude mcp add opslens -- /absolute/path/to/.venv/bin/opslens --corpus /absolute/path/to/OpsLens/data
```

**Claude Desktop** (edit `claude_desktop_config.json`, then restart the app)

```json
{
  "mcpServers": {
    "opslens": {
      "command": "/absolute/path/to/.venv/bin/opslens",
      "args": ["--corpus", "/absolute/path/to/OpsLens/data"]
    }
  }
}
```

The config file lives at `~/Library/Application Support/Claude/` on macOS and `%APPDATA%\Claude\`
on Windows.

**Cursor** uses the same JSON shape in `~/.cursor/mcp.json`.

More options, including connecting over HTTP and putting authentication in front, are in
[`docs/CLIENTS.md`](docs/CLIENTS.md).

### Step 3: ask questions

Try prompts like these once connected:

- "My App Service CPU is pegged after a deploy. What should I check?"
- "The release pipeline fails at deploy but the build passes."
- "Which of our Terraform files open SSH to the whole internet?"
- "Use the incident_triage prompt for: queue backlog keeps growing."

Ask the assistant to cite its sources. Every result from `search_docs` includes the file and line
range, so you can open the original and verify the answer.

### Running it over HTTP

For a long-running server instead of a subprocess:

```bash
opslens --corpus data --transport streamable-http --host 127.0.0.1 --port 8000
```

The MCP endpoint is `http://127.0.0.1:8000/mcp`. **The server has no login or TLS of its own.**
Keep it on `127.0.0.1`, or put a reverse proxy with authentication in front before exposing it.

## Use your own docs

The bundled `data/` folder holds sample runbooks and Terraform so you can try the project. To use
your own:

1. Put Markdown runbooks (`.md`) and Terraform or Bicep files (`.tf`, `.bicep`) in any folder.
   Subfolders are fine.
2. Start OpsLens with `--corpus /path/to/your/folder`, or set `OPSLENS_CORPUS`.
3. The first start embeds every chunk, which takes longer. Results are cached on disk, and later
   starts only embed new or changed chunks.

**Tips for good results**

- Use clear headings in runbooks (Symptoms, Diagnosis, Mitigation, Rollback). Chunks follow headings.
- Put commands in code blocks, so they stay attached to their explanation.
- Re-check the abstention thresholds on your own data. They were tuned for the bundled sample
  corpus. See [Configuration](#configuration) and `eval/README.md`.

## How well does it work

Measured on 48 hand-written questions over the bundled corpus (15 runbooks, 13 IaC files, 95
chunks): 38 answerable, 10 not answerable, across keyword, paraphrase, IaC and multi-hop
categories. Top 5 results, CPU only.

| Mode | Found the right file in top 5 | Correctly refused out-of-scope | Wrongly refused in-scope | Median latency |
|---|---|---|---|---|
| `bm25` | 0.82 | 0.70 | 0.08 | 0.1 ms |
| `vector` | 0.82 | 0.60 | 0.13 | 5 ms |
| `hybrid` | 0.87 | 0.80 | 0.13 | 4 ms |
| **`hybrid_rerank`** (default) | **0.89** | 0.70 | **0.11** | 349 ms |

**Read these numbers with care.**

- The question set is small. The confidence interval for the top score is roughly 0.76 to 0.96, so
  differences of a few points between modes are noise.
- The refusal thresholds were tuned on the same questions, so the refusal columns are optimistic.
- Questions phrased very differently from the runbook (paraphrases) are the weak spot: 0.33 to
  0.75 depending on mode. Keyword and multi-hop questions score 1.00 in every mode.
- `hybrid_rerank` is the most accurate but about 80 times slower than `hybrid`. Choose `hybrid`
  when speed matters.

Reproduce the table yourself:

```bash
pip install -e ".[dev,ml]"
python eval/run_eval.py            # all four modes; writes eval/results/latest.md and latest.json
python eval/run_eval.py --gate     # exit with an error if the default mode misses its thresholds
python eval/run_eval.py --tune     # sweep abstention thresholds
```

Details are in [`eval/README.md`](eval/README.md). CI runs the gate on every push.

## Configuration

Set these as environment variables, or pass the flags shown.

| Variable | Default | Meaning |
|---|---|---|
| `OPSLENS_CORPUS` | `data` | Folder of docs to index (`--corpus`) |
| `OPSLENS_MODE` | `hybrid_rerank` | `bm25`, `vector`, `hybrid` or `hybrid_rerank`. Falls back to `bm25` with a warning if the `ml` extra is missing. |
| `OPSLENS_EMBEDDER` | `fastembed` | `fastembed`, `ollama` (needs a local Ollama server), or `hashing` (offline, for tests) |
| `OPSLENS_CACHE_DIR` | `.opslens_cache` | Where embeddings are cached. Must be writable. |
| `OPSLENS_BM25_MIN`, `OPSLENS_COSINE_MIN`, `OPSLENS_RERANK_MIN` | 6.0, 0.668, -7.5 | Abstention thresholds for the `bm25`, `vector` and `hybrid_rerank` modes |
| `OPSLENS_HYBRID_COSINE_MIN`, `OPSLENS_HYBRID_BM25_MIN` | 0.70, 8.0 | `hybrid` refuses only when both signals are below these |
| `OPSLENS_LOG` | `INFO` | Log level. Logs go to stderr, one JSON line per tool call. |

CLI flags: `--corpus`, `--transport stdio|streamable-http`, `--host` (default `127.0.0.1`),
`--port` (default `8000`).

Thresholds depend on corpus size and on the models. After changing either, re-tune with
`python eval/run_eval.py --tune` and use questions of your own that were not used for tuning.

## Docker and deployment

```bash
docker compose up --build          # serves http://127.0.0.1:8000/mcp, bound to localhost only
```

The compose file mounts `./data` read-only, runs as a non-root user and drops all Linux
capabilities. **The Docker image has not been built or run yet** (the environment this project was
developed in had no Docker daemon), so treat it as untested until you build it once.

A Terraform module for a free Oracle Cloud Always Free VM is in [`deploy/`](deploy/), with
instructions in [`docs/DEPLOY.md`](docs/DEPLOY.md). It passes `terraform validate` but has never
been applied. Free-tier terms change, so set a budget alert before creating anything.

## Troubleshooting

| Symptom | Likely cause and fix |
|---|---|
| `opslens: command not found` | The virtual environment is not active. Run `source .venv/bin/activate`, or use the full path to `.venv/bin/opslens` in client configs. |
| The first start is slow | The two models are downloading (about 150 MB) and the corpus is being embedded. This happens once. Later starts take under a second. Set `FASTEMBED_CACHE_PATH` to control where models are stored. |
| Log says it fell back to `bm25` | The `ml` extra is not installed, or the model download failed. Run `pip install -e ".[ml]"` and check your internet connection. |
| The client shows no OpsLens tools | Use absolute paths in the client config, restart the client, and check that `opslens --corpus <path>` runs without errors in a terminal. |
| `found=false` for a question you expect to be covered | Rephrase with terms from your docs, or lower the threshold (see Configuration). Paraphrases are the weakest case. |
| Cannot write the embedding cache | Set `OPSLENS_CACHE_DIR` to a writable folder (required in read-only containers). |

## Known limits

- The IaC scanner uses simple pattern rules. It is not a replacement for tools such as tfsec or checkov.
- The bundled runbooks and IaC are written examples, not real incident data.
- The evaluation set is small and its thresholds are tuned on it. Measure on your own data before relying on any number.
- The Ollama embedding option is implemented but has not been run.
- There is no query rewriting, so very short or vague questions retrieve poorly.
- The HTTP transport has no built-in authentication or TLS.

## Project layout and development

```
src/opslens/   chunking, retrieval (BM25), embeddings, vector, hybrid (fusion), rerank, search, iac_scan, server
data/          bundled sample runbooks and Terraform/Bicep
eval/          golden questions, evaluation harness, results
tests/         pytest suite (runs offline; tests that download models are marked slow)
deploy/        Terraform for an Oracle Cloud Always Free VM
docs/          client configuration and deployment notes
```

```bash
pip install -e ".[dev,ml]"
ruff check .                       # lint
pytest -q                          # fast offline tests
pytest -m slow                     # also runs the test that downloads real models
python eval/run_eval.py --gate     # retrieval quality gate
```
