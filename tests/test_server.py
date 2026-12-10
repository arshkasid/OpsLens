import json
import os
import sys
from pathlib import Path

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

DATA = Path(__file__).resolve().parent.parent / "data"


async def _session_call(fn):
    env = {**os.environ, "OPSLENS_MODE": "hybrid", "OPSLENS_EMBEDDER": "hashing",
           "OPSLENS_COSINE_MIN": "0.0", "OPSLENS_BM25_MIN": "1.0",
           "OPSLENS_CACHE_DIR": str(DATA.parent / ".opslens_cache_test")}
    params = StdioServerParameters(command=sys.executable, args=["-m", "opslens.server",
                                   "--corpus", str(DATA)], env=env)
    async with stdio_client(params) as (r, w), ClientSession(r, w) as s:
        await s.initialize()
        return await fn(s)


@pytest.mark.anyio
async def test_tools_cited_result_and_abstention():
    async def run(s):
        tools = {t.name for t in (await s.list_tools()).tools}
        hit = await s.call_tool("search_docs", {"query": "pipeline deploy stage failed"})
        miss = await s.call_tool("search_docs", {"query": "quantum banana recipe"})
        return tools, json.loads(hit.content[0].text), json.loads(miss.content[0].text)

    tools, hit, miss = await _session_call(run)
    assert {"search_docs", "scan_iac_risks"} <= tools
    assert hit["found"] and ":" in hit["results"][0]["citation"]
    assert hit["results"][0]["citation"].startswith("runbooks/")
    assert miss == {"found": False, "results": []}


@pytest.fixture
def anyio_backend():
    return "asyncio"


def test_fallback_to_bm25_when_ml_unavailable(monkeypatch, caplog):
    from opslens.server import make_searcher

    monkeypatch.setenv("OPSLENS_EMBEDDER", "bogus")
    with caplog.at_level("WARNING", logger="opslens"):
        s = make_searcher(DATA, "hybrid")
    assert s.mode == "bm25" and "falling back" in caplog.text
