"""OpsLens MCP server: read-only tools, resources and prompts over a local DevOps corpus."""

from __future__ import annotations

import argparse
import importlib.util
import json
import logging
import os
import sys
import time
from pathlib import Path

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from .iac_scan import scan_dir
from .search import MODES, Searcher, build_searcher

log = logging.getLogger("opslens")
READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)


def _log_call(tool: str, started: float, hits: int | None = None) -> None:
    """One JSON line per tool call on stderr (stdout is reserved for the stdio transport)."""
    rec = {"event": "tool_call", "tool": tool,
           "latency_ms": round((time.perf_counter() - started) * 1000, 1)}
    if hits is not None:
        rec["hits"] = hits
    log.info(json.dumps(rec))


def default_mode() -> str:
    mode = os.environ.get("OPSLENS_MODE")
    if mode:
        return mode
    return "hybrid_rerank" if importlib.util.find_spec("fastembed") else "bm25"


def make_searcher(corpus: Path, mode: str | None = None) -> Searcher:
    """Build once at startup; fall back to BM25 with a warning if ML mode cannot start."""
    mode = mode or default_mode()
    if mode not in MODES:
        raise ValueError(f"OPSLENS_MODE must be one of {MODES}, got {mode!r}")
    started = time.perf_counter()
    try:
        searcher = build_searcher(corpus, mode)
        if mode == "hybrid_rerank" and searcher.reranker is not None:
            searcher.reranker.score("warmup", ["warmup"])  # surface model-load errors now
    except Exception as exc:  # missing extra, no network for model download, etc.
        if mode == "bm25":
            raise
        log.warning("mode %s unavailable (%s: %s); falling back to bm25", mode,
                    type(exc).__name__, exc)
        mode, searcher = "bm25", build_searcher(corpus, "bm25")
    log.info(json.dumps({"event": "index_built", "mode": mode,
                         "chunks": len(searcher.index.chunks),
                         "ms": round((time.perf_counter() - started) * 1000)}))
    return searcher


def build_server(corpus: Path, mode: str | None = None,
                 searcher: Searcher | None = None) -> MCPServer:
    corpus = corpus.resolve()
    searcher = searcher or make_searcher(corpus, mode)
    mcp = MCPServer(
        "opslens",
        instructions=(
            "Answer DevOps questions from the user's own runbooks and IaC. "
            "Always cite the returned source ranges. If search_docs returns no results, "
            "say the answer was not found instead of guessing."
        ),
    )

    @mcp.tool(annotations=READ_ONLY)
    def search_docs(query: str, k: int = 5) -> dict:
        """Search runbooks and IaC. Returns cited chunks, or found=false when nothing matches."""
        t0 = time.perf_counter()
        hits = searcher.search(query, k=max(1, min(k, 10)))
        _log_call("search_docs", t0, len(hits))
        return {
            "found": bool(hits),
            "results": [
                {"citation": h.chunk.citation, "heading": h.chunk.heading,
                 "score": round(h.score, 3), "text": h.chunk.text}
                for h in hits
            ],
        }

    @mcp.tool(annotations=READ_ONLY)
    def scan_iac_risks(path: str = "") -> dict:
        """Heuristic security scan of Terraform/Bicep files under the corpus (optionally a subpath)."""
        t0 = time.perf_counter()
        findings = scan_dir(corpus, path)
        _log_call("scan_iac_risks", t0, len(findings))
        return {"count": len(findings), "findings": [f.__dict__ for f in findings]}

    @mcp.resource("runbook://{name}", mime_type="text/markdown")
    def runbook(name: str) -> str:
        """A runbook from data/runbooks by name (without extension)."""
        path = (corpus / "runbooks" / f"{name}.md").resolve()
        if corpus not in path.parents or not path.is_file():
            raise ValueError(f"unknown runbook: {name}")
        return path.read_text(encoding="utf-8")

    @mcp.prompt()
    def incident_triage(symptom: str) -> str:
        """Structured first-response triage for an incident."""
        return (
            f"Incident symptom: {symptom}\n\n"
            "1. Call search_docs for relevant runbooks.\n"
            "2. List the three most likely causes, each with a cited source.\n"
            "3. Give the first diagnostic command or check for each cause.\n"
            "4. State what you could not find; do not invent steps."
        )

    @mcp.prompt()
    def review_terraform_change(path: str) -> str:
        """Review a Terraform path for risk before merge."""
        return (
            f"Call scan_iac_risks for '{path}', then search_docs for related guidance. "
            "Summarise each finding with severity, file:line, and a concrete fix."
        )

    return mcp


def main() -> None:
    parser = argparse.ArgumentParser(prog="opslens")
    parser.add_argument("--corpus", default=os.environ.get("OPSLENS_CORPUS", "data"))
    parser.add_argument("--transport", choices=["stdio", "streamable-http"], default="stdio")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    logging.basicConfig(stream=sys.stderr, level=os.environ.get("OPSLENS_LOG", "INFO"),
                        format="%(asctime)s %(levelname)s %(name)s %(message)s")
    server = build_server(Path(args.corpus))
    if args.transport == "streamable-http":
        server.run(transport="streamable-http", host=args.host, port=args.port)
    else:
        server.run(transport="stdio")


if __name__ == "__main__":
    main()
