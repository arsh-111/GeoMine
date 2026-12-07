"""FastAPI service (CLAUDE.md §9). Run: uvicorn src.api.main:app --host 0.0.0.0 --port 8000

GEOMINE_STRICT_STARTUP=true (Docker default) -> refuse to start when artefacts are missing (fail fast with
a clear message). Otherwise start "degraded" and answer 503 on data endpoints.
"""

from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse

from src.analyst.service import Analyst, AnalystUnavailable
from src.api import schemas as S
from src.api import services
from src.api.store import ArtefactStore
from src.utils.config import load_yaml

log = logging.getLogger("api")
_SA = load_yaml("data_sources")["study_area"]
_T = load_yaml("explanations")["targets"]
LAT = dict(ge=_SA["lat_min"], le=_SA["lat_max"], description="latitude, EPSG:4283, inside the study area")
LON = dict(ge=_SA["lon_min"], le=_SA["lon_max"], description="longitude, EPSG:4283, inside the study area")


def _strict_default() -> bool:
    return os.getenv("GEOMINE_STRICT_STARTUP", "false").lower() in ("1", "true", "yes")


def create_app(data_dir: Path | None = None, strict: bool | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        store = ArtefactStore(data_dir or os.getenv("GEOMINE_DATA_DIR") or None)
        if not store.ready and (strict if strict is not None else _strict_default()):
            raise RuntimeError(
                f"GeoMine API cannot start: missing artefacts {store.missing} {store.error or ''}"
                " - run `python scripts/run_all.py` (step 1) before `docker compose up`."
            )
        app.state.store = store
        app.state.analyst = Analyst(store) if store.ready else None
        yield

    app = FastAPI(
        title="GeoMine IOCG prospectivity API",
        version="0.6.0",
        lifespan=lifespan,
        description=S.INTERPRETATION,
    )

    def store_dep(request: Request) -> ArtefactStore:
        store: ArtefactStore = request.app.state.store
        if not store.ready:
            raise HTTPException(
                503,
                detail=f"artefacts not available: {store.missing or store.error}; "
                "run `python scripts/run_all.py` first",
            )
        return store

    def parse_bbox(bbox: str | None) -> list[float] | None:
        if bbox is None:
            return None
        try:
            v = [float(x) for x in bbox.split(",")]
        except ValueError:
            raise HTTPException(
                422, detail="bbox must be 'min_lon,min_lat,max_lon,max_lat' numbers"
            ) from None
        if len(v) != 4 or not (v[0] < v[2] and v[1] < v[3]):
            raise HTTPException(
                422, detail="bbox must be 4 numbers with min_lon < max_lon and min_lat < max_lat"
            )
        return v

    def not_in_grid(fn, *args):
        try:
            return fn(*args)
        except services.NotInGrid as e:
            raise HTTPException(404, detail=str(e)) from None

    @app.get("/health", response_model=S.Health)
    def health(request: Request):
        st: ArtefactStore = request.app.state.store
        return S.Health(
            status="ok" if st.ready else "degraded",
            model_versions=st.manifest["model_versions"] if st.ready else {},
            llm_provider=os.getenv("LLM_PROVIDER", "deterministic"),
            missing_artefacts=list(st.missing),
            detail="ready" if st.ready else f"run scripts/run_all.py first ({st.error or 'missing'})",
        )

    @app.get("/meta", response_model=S.Meta)
    def meta(store: ArtefactStore = Depends(store_dep)):
        return services.meta(store)

    @app.get("/cell", response_model=S.CellSummary)
    def cell(lat: float = Query(**LAT), lon: float = Query(**LON), store: ArtefactStore = Depends(store_dep)):
        return not_in_grid(services.cell, store, lat, lon)

    @app.get("/explain", response_model=S.Explanation)
    def explain(
        lat: float = Query(**LAT), lon: float = Query(**LON), store: ArtefactStore = Depends(store_dep)
    ):
        return not_in_grid(services.explain, store, lat, lon)

    def _targets(store, n, min_km_from_known, bbox, min_separation_km, include_offshore, model="baseline"):
        return not_in_grid(
            services.targets,
            store,
            n,
            min_km_from_known,
            parse_bbox(bbox),
            min_separation_km,
            include_offshore,
            model,
        )

    @app.get("/models", response_model=S.ModelsResponse)
    def models(store: ArtefactStore = Depends(store_dep)):
        return services.models(store)

    target_params = dict(
        n=Query(_T["default_n"], ge=1, le=_T["max_n"]),
        min_km_from_known=Query(
            0.0, ge=0, le=500, description="post-hoc filter: km from any Appendix A deposit"
        ),
        bbox=Query(None, description="min_lon,min_lat,max_lon,max_lat"),
        min_separation_km=Query(float(_T["default_min_separation_km"]), ge=0, le=500),
        include_offshore=Query(False, description="include cells in the approximate offshore polygon"),
        model=Query("baseline", description="ranking model: baseline (served) or model_PUBAG (experimental)"),
    )

    @app.get("/targets", response_model=S.TargetsResponse)
    def targets(
        n: int = target_params["n"],
        min_km_from_known: float = target_params["min_km_from_known"],
        bbox: str | None = target_params["bbox"],
        min_separation_km: float = target_params["min_separation_km"],
        include_offshore: bool = target_params["include_offshore"],
        model: S.RankingModel = target_params["model"],
        store: ArtefactStore = Depends(store_dep),
    ):
        return _targets(store, n, min_km_from_known, bbox, min_separation_km, include_offshore, model)

    @app.get("/layers", response_model=list[S.LayerInfo])
    def layers(store: ArtefactStore = Depends(store_dep)):
        return [S.LayerInfo(**{k: d[k] for k in S.LayerInfo.model_fields}) for d in store.layers.values()]

    @app.get("/layers/deposits.geojson")
    def deposits(store: ArtefactStore = Depends(store_dep)):
        return store.deposits_geojson

    @app.get("/layers/targets.geojson")
    def targets_geojson(
        n: int = target_params["n"],
        min_km_from_known: float = target_params["min_km_from_known"],
        bbox: str | None = target_params["bbox"],
        min_separation_km: float = target_params["min_separation_km"],
        include_offshore: bool = target_params["include_offshore"],
        model: S.RankingModel = target_params["model"],
        store: ArtefactStore = Depends(store_dep),
    ):
        return services.targets_geojson(
            _targets(store, n, min_km_from_known, bbox, min_separation_km, include_offshore, model)
        )

    @app.get("/layers/{name}/meta", response_model=S.LayerInfo)
    def layer_meta(name: str, store: ArtefactStore = Depends(store_dep)):
        if name not in store.layers:
            raise HTTPException(404, detail=f"unknown layer {name!r}; see /layers")
        d = store.layers[name]
        return S.LayerInfo(**{k: d[k] for k in S.LayerInfo.model_fields})

    @app.get("/layers/{name}.png", response_class=FileResponse)
    def layer_png(name: str, store: ArtefactStore = Depends(store_dep)):
        if name not in store.layers:
            raise HTTPException(404, detail=f"unknown layer {name!r}; see /layers")
        return FileResponse(store.layer_dir / f"{name}.png", media_type="image/png")

    @app.post("/ask", response_model=S.AskResponse)
    def ask(req: S.AskRequest, request: Request, store: ArtefactStore = Depends(store_dep)):
        """Grounded analyst. Numbers in the answer are validated against this request's tool outputs;
        LLM failures fall back to the deterministic provider (LLM_FALLBACK_TO_DETERMINISTIC)."""
        ctx = req.context
        if ctx is not None and not (
            _SA["lat_min"] <= ctx.lat <= _SA["lat_max"] and _SA["lon_min"] <= ctx.lon <= _SA["lon_max"]
        ):
            raise HTTPException(422, detail="context lat/lon must be inside the study area")
        try:
            return request.app.state.analyst.ask(
                req.question, ctx.model_dump() if ctx else None, [t.model_dump() for t in req.history]
            )
        except AnalystUnavailable as e:
            raise HTTPException(503, detail=f"LLM unavailable and fallback disabled: {e}") from None

    return app


logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
app = create_app()
