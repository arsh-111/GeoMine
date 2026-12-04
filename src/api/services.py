"""Business logic behind the routes (no FastAPI imports here, so it is unit-testable directly)."""

from __future__ import annotations

import numpy as np

from src.api import schemas as S
from src.api.store import ArtefactStore
from src.explanations.coverage import DATA_FLAGS, INFO_FLAGS, MODEL_FLAGS
from src.explanations.drivers import one_line_reason, reliability_reasons, top_drivers
from src.models.baseline import COMPONENTS

ATTRIBUTION = (
    "Contains data from Geoscience Australia, licensed under CC BY 4.0. Murr et al. (2019) IOCG "
    "mineral potential assessment; Huston et al. (2021; 2024 update) major Australian mineral "
    "deposits."
)


class NotInGrid(Exception):
    """Point inside the study area but not on a valid grid cell (-> 404)."""


def _row(store: ArtefactStore, i: int) -> dict:
    return store.table.iloc[i].to_dict()


def _split(s: str) -> list[str]:
    return [x for x in str(s).split(",") if x]


def _components(r: dict, prefix: str) -> S.Components:
    return S.Components(**{c: float(r[f"{prefix}{c}"]) for c in COMPONENTS})


def _summary(store: ArtefactStore, r: dict) -> dict:
    return dict(
        cell_id=r["cell_id"],
        lat=float(r["lat"]),
        lon=float(r["lon"]),
        score=float(r["score"]),
        percentile=float(r["percentile"]),
        components=_components(r, "comp_"),
        confidence=r["confidence"],
        model_version=store.manifest["model_versions"]["baseline"],
    )


def locate(store: ArtefactStore, lat: float, lon: float) -> dict:
    i = store.locate(lat, lon)
    if i is None:
        raise NotInGrid(
            f"({lat}, {lon}) is inside the study area but outside the valid 2 km grid (GA raster footprint)"
        )
    return _row(store, i)


def cell(store: ArtefactStore, lat: float, lon: float) -> S.CellSummary:
    return S.CellSummary(**_summary(store, locate(store, lat, lon)))


def drivers_for(store: ArtefactStore, r: dict):
    return top_drivers(r, store.catalogue, store.eps, store.ecfg["drivers"]["n"])


def explain(store: ArtefactStore, lat: float, lon: float) -> S.Explanation:
    r = locate(store, lat, lon)
    drv = drivers_for(store, r)
    flags = [f for f in (*DATA_FLAGS, *MODEL_FLAGS, *INFO_FLAGS, "offshore") if bool(r[f"flag_{f}"])]
    mv = store.manifest["model_versions"]
    ic = store.manifest["intercepts"]
    ml = {
        k: S.MLExplanation(
            model_version=mv[f"model_{k}"],
            percentile=float(r[f"pct_{k}"]),
            log_odds=float(r[f"logit_{k}"]),
            intercept=float(ic[f"model_{k}"]),
            component_contributions=_components(r, f"{k}_"),
        )
        for k in ("A", "B")
    }

    def ga(prefix: str) -> S.GAModel:
        return S.GAModel(
            final=float(r[f"ga_{prefix}"]),
            components=S.Components(
                source=float(r[f"ga_{prefix}_S_norm"]),
                energy=float(r[f"ga_{prefix}_D_norm"]),
                pathway=float(r[f"ga_{prefix}_P_norm"]),
                deposition=float(r[f"ga_{prefix}_T_norm"]),
            ),
        )

    return S.Explanation(
        **_summary(store, r),
        top_drivers=[d.text for d in drv],
        drivers=[
            S.Driver(kind=d.kind, name=d.name, component=d.component, points=round(d.points, 4), text=d.text)
            for d in drv
        ],
        decomposition=S.Decomposition(
            floor_score=float(store.manifest["floor_score"]),
            deductions=_components(r, "ded_"),
            component_gains=_components(r, "gain_"),
            layer_points={k: float(r[f"pts_{k}"]) for k in store.catalogue if r[f"pts_{k}"] > 0},
        ),
        coverage=S.Coverage(
            confidence=r["confidence"],
            missing_layers=_split(r["missing_layers"]),
            thin_layers=_split(r["thin_layers"]),
            flags=flags,
            reasons=reliability_reasons(r, store.ecfg),
            footprint_frac=float(r["footprint_frac"]),
            dist_known_iocg_km=float(r["dist_iocg_km"]),
            dist_any_deposit_km=float(r["dist_known_km"]),
            offshore=bool(r["offshore"]),
        ),
        ml=S.MLBlock(
            model_A=ml["A"],
            model_B=ml["B"],
            uncertainty=S.Uncertainty(
                refit_pct_std=float(r["pct_std"]),
                refit_p10_p90_width=float(r["pct_p10_p90"]),
                top10_share=float(r["top10_share"]),
            ),
        ),
        reference=S.Reference(
            ga_potential=S.GAReference(comprehensive=ga("IOCG_Final"), consistently_mapped=ga("IOCG_C"))
        ),
        layer_values={
            k: (None if np.isnan(r[f"val_{k}"]) else float(r[f"val_{k}"])) for k in store.catalogue
        },
    )


def targets(
    store: ArtefactStore,
    n: int,
    min_km_from_known: float,
    bbox: list[float] | None,
    min_separation_km: float,
    include_offshore: bool,
) -> S.TargetsResponse:
    """Greedy spatially separated top-n by the ranking (baseline score, then Model A, then stability).
    ``min_km_from_known`` filters candidates AFTER scoring (post-hoc, never a feature)."""
    t = store.table
    ok = t.dist_known_km.to_numpy() >= min_km_from_known
    if not include_offshore:
        ok &= ~t.offshore.to_numpy()
    if bbox:
        lon, lat = t.lon.to_numpy(), t.lat.to_numpy()
        ok &= (lon >= bbox[0]) & (lon <= bbox[2]) & (lat >= bbox[1]) & (lat <= bbox[3])
    picked: list[int] = []
    sep_m = min_separation_km * 1000.0
    for i in store.order[ok[store.order]]:
        if picked and np.min(np.hypot(*(store.xy[picked] - store.xy[i]).T)) < sep_m:
            continue
        picked.append(int(i))
        if len(picked) == n:
            break
    out = []
    for rank, i in enumerate(picked, 1):
        r = _row(store, i)
        drv = drivers_for(store, r)
        out.append(
            S.Target(
                rank=rank,
                cell_id=r["cell_id"],
                lat=float(r["lat"]),
                lon=float(r["lon"]),
                score=float(r["score"]),
                percentile=float(r["percentile"]),
                confidence=r["confidence"],
                dist_any_deposit_km=float(r["dist_known_km"]),
                reason=one_line_reason(drv),
                top_drivers=[d.text for d in drv],
            )
        )
    return S.TargetsResponse(
        n_requested=n,
        n_returned=len(out),
        min_km_from_known=min_km_from_known,
        min_separation_km=min_separation_km,
        bbox=bbox,
        include_offshore=include_offshore,
        ranking="baseline score desc; ties: Model A percentile desc, refit spread asc, cell id",
        targets=out,
    )


def targets_geojson(resp: S.TargetsResponse) -> dict:
    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [t.lon, t.lat]},
                "properties": t.model_dump(exclude={"lat", "lon"}),
            }
            for t in resp.targets
        ],
    }


def meta(store: ArtefactStore) -> S.Meta:
    m = store.manifest
    return S.Meta(
        region={
            "name": "Tennant Creek - Mount Isa (northern Australia)",
            "study_area": store.sources["study_area"],
            "grid_footprint_lonlat": [
                store.spec.lon_min,
                store.spec.lat_min,
                store.spec.lon_max,
                store.spec.lat_max,
            ],
        },
        grid={
            "cell_size_m": store.spec.cell,
            "nrows": store.spec.nrows,
            "ncols": store.spec.ncols,
            "x_min": store.spec.x_min,
            "y_max": store.spec.y_max,
            "n_valid_cells": m["n_cells"],
            "cell_id_format": "c_{row}_{col}",
        },
        crs={
            "grid": store.spec.crs,
            "input": store.spec.source_crs,
            "overlays": "EPSG:3857 PNG, lon/lat bounds",
        },
        sources=[
            {"key": k, "url": v.get("url"), "role": v.get("role")}
            for k, v in store.sources["sources"].items()
        ],
        model_versions=m["model_versions"],
        primary_score=m["primary_score"],
        validation=m["validation"],
        confidence_counts=m["confidence_counts"],
        attribution=ATTRIBUTION,
    )
