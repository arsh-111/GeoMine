"""MCP protocol tests: start the real server (python -m src.mcp_server) over stdio, discover and call tools.

Uses the official MCP client; no mocks. Skipped when the artefacts (step 1) are not built.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys

import pytest

from src.utils.config import REPO_ROOT

mcp = pytest.importorskip("mcp")
from mcp import ClientSession, StdioServerParameters  # noqa: E402
from mcp.client.stdio import stdio_client  # noqa: E402

BUILT = (REPO_ROOT / "data/outputs/cell_table.parquet").exists()
pytestmark = pytest.mark.skipif(not BUILT, reason="artefacts not built")
EXPECTED = {
    "get_health", "get_metadata", "get_cell", "explain_cell", "get_targets", "compare_regions",
    "get_layer", "get_model_metrics", "get_feature_importance", "ask_analyst",
}  # fmt: skip


def _session_run(calls: list[tuple[str, dict]]):
    async def go():
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "src.mcp_server"],
            cwd=str(REPO_ROOT),
            env={**os.environ, "PYTHONPATH": str(REPO_ROOT), "LLM_PROVIDER": "deterministic"},
        )
        async with stdio_client(params) as (r, w), ClientSession(r, w) as s:
            await s.initialize()
            tools = await s.list_tools()
            out = []
            for name, args in calls:
                res = await s.call_tool(name, args)
                out.append((res.isError, json.loads(res.content[0].text)))
            return tools, out

    return asyncio.run(go())


@pytest.fixture(scope="module")
def run():
    tools, out = _session_run(
        [
            ("get_health", {}),
            ("explain_cell", {"lat": -20.70, "lon": 140.50}),
            ("get_targets", {"n": 3, "min_km_from_known": 10, "model": "model_PUBAG"}),
            ("get_model_metrics", {}),
            ("get_cell", {"lat": 0.0, "lon": 0.0}),
            ("ask_analyst", {"question": "What is the probability of a 10 Mt deposit here?"}),
            ("get_feature_importance", {"model": "model_PUBAG", "n": 3}),
        ]
    )
    return tools, dict(
        zip(["health", "explain", "targets", "models", "outside", "ask", "imp"], out, strict=True)
    )


def test_tool_discovery_lists_every_tool_with_schema(run):
    tools, _ = run
    names = {t.name for t in tools.tools}
    assert names == EXPECTED
    explain = next(t for t in tools.tools if t.name == "explain_cell")
    assert set(explain.inputSchema["required"]) == {"lat", "lon"}


def test_calls_return_the_same_numbers_as_the_shared_service(run):
    from src.api import services
    from src.api.store import ArtefactStore

    _, r = run
    err, h = r["health"]
    assert not err and h["status"] == "ok" and h["served_model"] == "baseline"
    err, e = r["explain"]
    ref = services.explain(ArtefactStore(), -20.70, 140.50)
    assert not err and e["score"] == round(ref.score, 1) and e["cell_id"] == ref.cell_id
    assert e["model_PUBAG"]["percentile"] == round(ref.ml.model_PUBAG.percentile, 1)


def test_pubag_targets_metrics_and_errors(run):
    _, r = run
    err, t = r["targets"]
    assert not err and t["model"] == "model_PUBAG" and t["n_returned"] == 3
    assert all(x["km_from_nearest_known_deposit"] >= 10 and "model_percentile" in x for x in t["targets"])
    _, m = r["models"]
    roles = {x["name"]: x["role"] for x in m["models"]}
    assert roles["baseline"] == "served" and roles["model_PUBAG"] == "experimental"
    _, o = r["outside"]
    assert "error" in o  # out-of-area coordinates -> tool error, not a crash
    _, a = r["ask"]
    assert a["grounded"] and a["fallback_used"] is False and "relative ranking" in a["answer"].lower()
    _, imp = r["imp"]
    assert len(imp["importance"]) == 3 and imp["unit"] == "log-odds"
