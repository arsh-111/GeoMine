"""GeoMine MCP server (FastMCP from the official MCP Python SDK).

Every tool calls the SAME code as the REST API and the analyst: ``src.api.services`` (via the analyst
``Toolbox``, which adds argument validation) and ``src.analyst.service.Analyst`` for ``ask_analyst``.
No scoring
logic lives here.

Run:
  python -m src.mcp_server                      # stdio transport (MCP clients such as Claude Desktop)
  MCP_TRANSPORT=streamable-http MCP_HOST=0.0.0.0 MCP_PORT=8001 python -m src.mcp_server   # HTTP, path /mcp
Needs the artefacts from step 1 (python scripts/run_all.py); GEOMINE_DATA_DIR overrides the data folder.
"""

from __future__ import annotations

import logging
import os
import sys
from functools import cache

from mcp.server.fastmcp import FastMCP

from src.analyst.service import Analyst
from src.analyst.tools import Toolbox, ToolError
from src.api import services
from src.api.store import ArtefactStore

log = logging.getLogger("mcp_server")
mcp = FastMCP(
    "geomine",
    instructions="IOCG prospectivity for Tennant Creek - Mount Isa. Scores are relative rankings (regional "
    "percentiles), never probabilities of discovery. Unlabelled cells are not confirmed negatives.",
    host=os.getenv("MCP_HOST", "127.0.0.1"),
    port=int(os.getenv("MCP_PORT", "8001")),
)


@cache
def _store() -> ArtefactStore:
    store = ArtefactStore(os.getenv("GEOMINE_DATA_DIR") or None)
    if not store.ready:
        raise RuntimeError(
            f"artefacts missing ({store.missing or store.error}): run scripts/run_all.py first"
        )
    return store


@cache
def _analyst() -> Analyst:
    return Analyst(_store())


def _tool(name: str, **args) -> dict:
    """Run one analyst tool (same validation as /ask); errors come back as {'error': ...}, not exceptions."""
    call = Toolbox(_store()).call(name, args)
    return call.result if call.ok else {"error": call.error}


@mcp.tool()
def get_health() -> dict:
    """Service status, loaded model versions and the served model."""
    s = _store()
    return {
        "status": "ok" if s.ready else "degraded",
        "model_versions": s.manifest["model_versions"],
        "served_model": s.manifest["validation"].get("served_model", s.manifest["primary_score"]),
    }


@mcp.tool()
def get_metadata() -> dict:
    """Region, grid, model versions and spatial-CV validation metrics (number of deposits tested)."""
    return _tool("get_metadata")


@mcp.tool()
def get_cell(lat: float, lon: float) -> dict:
    """Baseline score (0-100 relative ranking), regional percentile, components and confidence at lat/lon."""
    return _tool("get_cell", lat=lat, lon=lon)


@mcp.tool()
def explain_cell(lat: float, lon: float) -> dict:
    """Explanation of the 2 km cell at lat/lon: drivers, coverage, GA reference, PU-bagging comparison."""
    return _tool("explain_cell", lat=lat, lon=lon)


@mcp.tool()
def get_targets(n: int = 5, min_km_from_known: float = 0.0, model: str = "baseline") -> dict:
    """Spatially separated top-n targets; model = 'baseline' (served) or 'model_PUBAG' (experimental)."""
    return _tool("get_targets", n=n, min_km_from_known=min_km_from_known, model=model)


@mcp.tool()
def compare_regions(zones: list[str]) -> dict:
    """Side-by-side statistics of named zones from configs/places.yaml (e.g. east_of_tennant_creek)."""
    return _tool("compare_regions", zones=zones)


@mcp.tool()
def get_layer(name: str) -> dict:
    """Map-overlay metadata (title, legend, bounds, PNG path) for a layer; unknown -> list of names."""
    layers = _store().layers
    if name not in layers:
        return {"error": f"unknown layer {name!r}", "available": sorted(layers)}
    return {k: layers[name][k] for k in ("name", "title", "description", "url", "bounds", "legend")}


@mcp.tool()
def get_model_metrics() -> dict:
    """All models (served baseline, Model A/B, PU bagging): role, version, out-of-fold metrics, selection."""
    return _tool("get_model_metrics")


@mcp.tool()
def get_feature_importance(model: str = "model_PUBAG", n: int = 10) -> dict:
    """Global layer importance (mean |contribution|) for 'model_PUBAG' or 'baseline'. Not causation."""
    if model not in ("model_PUBAG", "baseline") or not 1 <= int(n) <= 31:
        return {"error": "model must be 'model_PUBAG' or 'baseline' and n 1-31"}
    try:
        return services.feature_importance(_store(), model, int(n))
    except services.NotInGrid as e:
        return {"error": str(e)}


@mcp.tool()
def ask_analyst(question: str, lat: float | None = None, lon: float | None = None) -> dict:
    """Grounded analyst (same as POST /ask): answer, tool calls, provider, fallback and grounding flags."""
    ctx = {"lat": lat, "lon": lon} if lat is not None and lon is not None else None
    if ctx is not None:
        try:
            Toolbox(_store())._latlon(lat, lon)
        except ToolError as e:
            return {"error": str(e)}
    return _analyst().ask(question, ctx)


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        stream=sys.stderr,  # stdout carries the stdio protocol
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    transport = os.getenv("MCP_TRANSPORT", "stdio")
    _store()  # fail fast with a clear message before serving
    mcp.run(transport=transport)


if __name__ == "__main__":
    main()
