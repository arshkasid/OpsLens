from pathlib import Path

from opslens.chunking import chunk_iac, chunk_markdown
from opslens.iac_scan import scan_dir
from opslens.retrieval import Index

DATA = Path(__file__).resolve().parent.parent / "data"


def test_markdown_chunks_by_heading_with_line_ranges():
    chunks = chunk_markdown("a.md", "# A\nx\n## B\ny\n")
    assert [c.heading for c in chunks] == ["A", "B"]
    assert chunks[0].citation == "a.md:1-2"


def test_markdown_ignores_headings_inside_code_fences():
    chunks = chunk_markdown("a.md", "# A\n```\n# not a heading\n```\n")
    assert len(chunks) == 1


def test_iac_chunks_by_block():
    chunks = chunk_iac("x.tf", 'resource "a" "b" {\n}\nvariable "v" {\n}\n')
    assert len(chunks) == 2


def test_search_finds_relevant_runbook_with_citation():
    hits = Index.from_dir(DATA).search("pipeline deploy stage failed service connection")
    assert hits and hits[0].chunk.source == "runbooks/failed-pipeline-deploy.md"


def test_search_abstains_on_unrelated_query():
    assert Index.from_dir(DATA).search("quantum banana recipe") == []


def test_scan_flags_open_ingress_and_public_bucket():
    rules = {f.rule for f in scan_dir(DATA)}
    assert {"open-ingress", "public-bucket"} <= rules


def test_scan_rejects_path_escape():
    import pytest

    with pytest.raises(ValueError):
        scan_dir(DATA, "../")


def test_scan_flags_bicep_colon_syntax():
    from opslens.iac_scan import scan_text

    src = ("resource a 'x' = {\n  properties: {\n    httpsOnly: false\n"
           "    minimumTlsVersion: 'TLS1_0'\n    allowBlobPublicAccess: true\n"
           "    encrypted: false\n  }\n}\n")
    rules = {f.rule for f in scan_text("a.bicep", src)}
    assert {"http-only", "weak-tls", "public-bucket", "unencrypted-storage"} <= rules
    assert scan_text("b.bicep", "httpsOnly: true\nminimumTlsVersion: 'TLS1_2'\n") == []


def test_stopwords_do_not_match():
    from opslens.retrieval import tokenize

    assert tokenize("How do I fix the pipeline") == ["fix", "pipeline"]
