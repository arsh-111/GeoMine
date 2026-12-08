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


def has_pubag(store: ArtefactStore) -> bool:
    return "pct_PUBAG" in store.table.columns and "model_PUBAG" in store.manifest["model_versions"]


def pubag_drivers(store: ArtefactStore, r: dict, n: int) -> list[str]:
    """Largest |PU-bagging layer contributions| in words (log-odds vs the declared reference cell)."""
    contrib = {k: float(r[f"puc_{k}"]) for k in store.catalogue if f"puc_{k}" in r}
    out = []
    for k, v in sorted(contrib.items(), key=lambda kv: -abs(kv[1]))[:n]:
        c = store.catalogue[k]
        out.append(
            f"{k} ({c['component']}): {c['note']} - {'raises' if v > 0 else 'lowers'} the PU-bagging "
            f"log-odds by {abs(v):.2f} relative to the reference cell"
        )
    return out


def pubag_explanation(store: ArtefactStore, r: dict) -> S.MLExplanation:
    m = store.manifest
    return S.MLExplanation(
        model_version=m["model_versions"]["model_PUBAG"],
        percentile=float(r["pct_PUBAG"]),
        log_odds=float(r["logit_PUBAG"]),
        intercept=float(m["intercepts"]["model_PUBAG"]),
        component_contributions=_components(r, "PUBAG_"),
        attribution=m.get("attribution", {}).get("model_PUBAG", "integrated gradients"),
        feature_contributions={k: round(float(r[f"puc_{k}"]), 6) for k in store.catalogue if f"puc_{k}" in r},
        top_drivers=pubag_drivers(store, r, store.ecfg["drivers"]["n"]),
        ensemble_disagreement=S.EnsembleDisagreement(
            member_logodds_std=float(r["pubag_std_logodds"]),
            member_percentile_std=float(r["pubag_pct_std"]),
        ),
    )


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
    ml["PUBAG"] = pubag_explanation(store, r) if has_pubag(store) else None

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
            model_PUBAG=ml["PUBAG"],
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
    model: str = "baseline",
) -> S.TargetsResponse:
    """Greedy spatially separated top-n by the ranking (baseline: score, then Model A, then stability;
    model_PUBAG: PU-bagging percentile, then member agreement). ``min_km_from_known`` filters candidates
    AFTER scoring (post-hoc, never a feature)."""
    t = store.table
    if model == "model_PUBAG":
        if not has_pubag(store):
            raise NotInGrid("model_PUBAG is not available in these artefacts")  # -> 404
        order = store.pubag_order
        ranking = "PU-bagging percentile desc; ties: member disagreement asc, cell id"
    else:
        order, ranking = (
            store.order,
            "baseline score desc; ties: Model A percentile desc, refit spread asc, cell id",
        )
    ok = t.dist_known_km.to_numpy() >= min_km_from_known
    if not include_offshore:
        ok &= ~t.offshore.to_numpy()
    if bbox:
        lon, lat = t.lon.to_numpy(), t.lat.to_numpy()
        ok &= (lon >= bbox[0]) & (lon <= bbox[2]) & (lat >= bbox[1]) & (lat <= bbox[3])
    picked: list[int] = []
    sep_m = min_separation_km * 1000.0
    for i in order[ok[order]]:
        if picked and np.min(np.hypot(*(store.xy[picked] - store.xy[i]).T)) < sep_m:
            continue
        picked.append(int(i))
        if len(picked) == n:
            break
    out = []
    for rank, i in enumerate(picked, 1):
        r = _row(store, i)
        if model == "model_PUBAG":  # reasons come from the model that ranked the target
            texts = pubag_drivers(store, r, store.ecfg["drivers"]["n"])
            reason, mpct = "PU bagging: " + texts[0].split(" - ")[0], float(r["pct_PUBAG"])
        else:
            drv = drivers_for(store, r)
            texts, reason, mpct = [d.text for d in drv], one_line_reason(drv), None
        # the keys store.order sorts ties by, so clients can show why tied scores are in this order
        tie = {} if model == "model_PUBAG" else {
            "tiebreak_model_A_percentile": float(r["pct_A"]),
            "tiebreak_refit_pct_std": float(r["pct_std"]),
        }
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
                reason=reason,
                top_drivers=texts,
                model_percentile=mpct,
                **tie,
            )
        )
    return S.TargetsResponse(
        model=model,
        n_requested=n,
        n_returned=len(out),
        min_km_from_known=min_km_from_known,
        min_separation_km=min_separation_km,
        bbox=bbox,
        include_offshore=include_offshore,
        ranking=ranking,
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


MODEL_TEXT = {
    "baseline": "Label-free mineral-system baseline: fuzzy-OR components, epsilon-clipped weighted geometric "
    "mean. Weights set a priori, never fitted to deposits.",
    "model_A": "L2 logistic regression on 30 layers (median impute + missing indicators, standardise); C by "
    "inner spatial CV. PU-style: positives vs unlabelled background.",
    "model_B": "Logistic regression on log(baseline component scores): learned weights for the 4 components.",
    "model_PUBAG": "PU bagging: mean of 20 logistic regressions, each on all positives + a 20:1 sample of "
    "unlabelled background (fixed C = 1). Unlabelled cells are background, not negatives.",
}


def models(store: ArtefactStore) -> S.ModelsResponse:
    """Every available model with its version, role, attribution method and out-of-fold validation."""
    m = store.manifest
    v = m["validation"]
    sel = v.get("selection", {})
    served = v.get("served_model", m["primary_score"])
    by_method = {r["method"]: r for r in v["metrics"]}
    attr = {
        "baseline": "exact log decomposition (layer points and component deductions sum to the score)",
        **m.get("attribution", {}),
    }
    out = []
    for name in ("baseline", "model_A", "model_B", "model_PUBAG"):
        if name not in m["model_versions"]:
            continue
        role = "served" if name == served else ("experimental" if name == "model_PUBAG" else "comparison")
        out.append(
            S.ModelInfo(
                name=name,
                version=m["model_versions"][name],
                role=role,
                description=MODEL_TEXT[name],
                attribution=attr.get(name, "linear contributions"),
                validation=by_method.get(name, {}),
                selection=sel.get("candidates", {}).get(name),
            )
        )
    return S.ModelsResponse(served_model=served, selection_rule=sel.get("rule", "n/a"), models=out)


def feature_importance(store: ArtefactStore, model: str = "model_PUBAG", n: int = 10) -> dict:
    """Global importance = mean |per-cell layer contribution| over all valid cells, for the given model.
    Baseline: layer points above the no-evidence floor (score points). PU bagging: integrated-gradient
    contributions (log-odds vs the reference cell). Association with the ranking, not geological causation."""
    prefix, unit = {"baseline": ("pts_", "score points"), "model_PUBAG": ("puc_", "log-odds")}[model]
    t = store.table
    cols = [prefix + k for k in store.catalogue if prefix + k in t.columns]
    if not cols:
        raise NotInGrid(f"no per-layer contributions for {model} in these artefacts")
    imp = t[cols].abs().mean().sort_values(ascending=False).head(n)
    rows = []
    for col, v in imp.items():
        k = col.removeprefix(prefix)
        c = store.catalogue[k]
        mean_signed = float(t[col].mean())
        rows.append(
            {
                "layer": k,
                "component": c["component"],
                "mean_abs_contribution": round(float(v), 4),
                "mean_signed_contribution": round(mean_signed, 4),
                "description": c["note"],
            }
        )
    return {
        "model": model,
        "unit": unit,
        "n_cells": len(t),
        "importance": rows,
        "note": "Mean absolute contribution over all valid cells: association with the ranking, "
        "not geological causation.",
    }
