"""OpsLens MCP server: read-only tools, resources and prompts over a local DevOps corpus."""

from __future__ import annotations

import argparse
import os
from pathlib import Path

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from .iac_scan import scan_dir
from .retrieval import Index

READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)


def build_server(corpus: Path) -> MCPServer:
    corpus = corpus.resolve()
    index = Index.from_dir(corpus)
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
        hits = index.search(query, k=max(1, min(k, 10)))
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
        findings = scan_dir(corpus, path)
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
    args = parser.parse_args()
    build_server(Path(args.corpus)).run(transport=args.transport)


if __name__ == "__main__":
    main()
