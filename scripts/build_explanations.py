"""Phase 4: per-cell explanation + reliability table served by the API.

Outputs
  data/outputs/cell_table.parquet   one row per valid cell: baseline score/percentile/components, exact
                                    deduction + layer points, ML scores and exact component attributions,
                                    refit uncertainty, coverage flags + confidence, GA reference (read-only)
  data/outputs/manifest.json        model versions, file checksums, identity errors, flag counts
  reports/explanations_summary.md
Usage: python scripts/build_explanations.py
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import logging
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.explanations.baseline_attrib import (  # noqa: E402
    component_deductions,
    component_gains,
    floor_score,
    layer_points,
)
from src.explanations.coverage import (  # noqa: E402
    LEVELS,
    build_flags,
    confidence,
    offshore_mask,
    thin_layers,
)
from src.explanations.ml_attrib import (  # noqa: E402
    ensemble_integrated_gradients,
    linear_contributions,
    to_components,
)
from src.features.build_features import feature_column, ml_feature_columns  # noqa: E402
from src.features.layer_audit import feature_entries  # noqa: E402
from src.models.baseline import COMPONENTS  # noqa: E402
from src.preprocessing.grid import build_grid_spec  # noqa: E402
from src.utils.config import REPO_ROOT, REPORTS_DIR, load_yaml  # noqa: E402
from src.utils.report import md_table  # noqa: E402

log = logging.getLogger("explanations")
PROC, OUT = REPO_ROOT / "data/processed", REPO_ROOT / "data/outputs"
TOL = 1e-6


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def validation_block(val_meta: dict) -> dict:
    """Spatial-CV results for /meta (from reports/validation_metrics.csv; the API mounts data/ only)."""
    m = pd.read_csv(REPORTS_DIR / "validation_metrics.csv")
    keep = ["baseline", "model_A", "model_B", "model_PUBAG", "GA_comprehensive", "GA_coverage"]
    head = m[m.method.isin(keep)].copy()
    mfa = val_meta.get("mean_fold_auc", {})
    worst = {k: v["worst_fold_auc"] for k, v in val_meta.get("fold_summary", {}).items()}
    head["mean_fold_auc"] = head.method.map(mfa)
    head["worst_fold_auc"] = head.method.map(worst)
    sel = val_meta.get("selection", {})
    return {
        "served_model": val_meta.get("served_model", "baseline"),
        "selection": {
            "rule": "docs/model_selection_protocol.md (mean-fold AUC primary; >= 0.02 gain with paired "
            "bootstrap CI > 0; capture@10 and worst-fold guards; exact layer-level attribution required)",
            "selected": sel.get("selected", "baseline"),
            "changed": sel.get("changed", False),
            "candidates": {
                c: {
                    "delta_mean_fold_auc": round(r["delta_mean_fold_auc"], 4),
                    "ci_95": [round(x, 4) for x in r["ci"]],
                    "qualifies": r["qualifies"],
                    "failed_checks": [k for k, v in r["checks"].items() if not v],
                }
                for c, r in sel.get("candidates", {}).items()
            },
        },
        "selection_metric": "mean of per-fold ROC-AUC over the outer spatial folds",
        "method": f"spatial block CV: {val_meta['folds']} folds, {val_meta['block_km']:.0f} km blocks, "
        f"{val_meta['buffer_km']:.0f} km buffer; pooled out-of-fold within-fold percentiles",
        "n_positive_cells_tested": val_meta["n_positive_cells"],
        "n_deposits_tested": val_meta["n_deposits"],
        "primary_metric": "capture rate at 10 % of area (AUC is biased: unlabelled cells are not negatives)",
        "metrics": json.loads(head.to_json(orient="records")),
        "ga_caveat": "GA maps were built knowing deposit locations: optimistic reference, not like-for-like.",
        "report": "reports/validation.md",
    }


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    fcfg, ecfg, places = load_yaml("features"), load_yaml("explanations"), load_yaml("places")
    spec = build_grid_spec(load_yaml("grid"))
    grid = pd.read_parquet(PROC / "grid.parquet")
    feats = pd.read_parquet(PROC / "features.parquet")
    base = pd.read_parquet(OUT / "baseline_scores.parquet")
    ml = pd.read_parquet(OUT / "ml_scores.parquet")
    unc = pd.read_parquet(OUT / "uncertainty.parquet")
    ga = pd.read_parquet(PROC / "ga_reference.parquet")
    strict = pd.read_parquet(PROC / "labels_strict.parquet")
    known = pd.read_parquet(PROC / "known_deposits.parquet")
    for name, t in [("features", feats), ("baseline", base), ("ml", ml), ("uncertainty", unc), ("ga", ga)]:
        if not t.cell_id.equals(grid.cell_id):
            raise RuntimeError(f"{name} table is not in grid order")

    # ---- baseline: exact decompositions ---------------------------------------------------------------
    ded = component_deductions(base)
    gains = component_gains(base, fcfg)
    pts = layer_points(feats, base, fcfg)
    s_floor = floor_score(fcfg)
    err_ded = float(np.max(np.abs(ded.sum(axis=1) - (100 - base.score))))
    err_gain = float(np.max(np.abs(gains.sum(axis=1) - (base.score - s_floor))))
    err_pts = float(np.max(np.abs(pts.sum(axis=1) - (base.score - s_floor))))
    log.info("identity errors: deductions %.2e, gains %.2e, layer points %.2e", err_ded, err_gain, err_pts)
    if max(err_ded, err_gain, err_pts) > TOL:
        log.error("decomposition identity violated")
        return 1

    # ---- ML: exact linear attributions ------------------------------------------------------------------
    comp_of = {feature_column(e): e["component"] for e in feature_entries(fcfg)}
    cols_a = ml_feature_columns(fcfg)
    model_a = joblib.load(OUT / "models/model_A.joblib")
    model_b = joblib.load(OUT / "models/model_B.joblib")
    ca, ia = linear_contributions(model_a, feats[cols_a].to_numpy("float64"), cols_a)
    xb = np.log(base[[f"comp_{c}" for c in COMPONENTS]].to_numpy("float64"))
    cb, ib = linear_contributions(model_b, xb, list(COMPONENTS))
    err_a = float(np.max(np.abs(ca.sum(axis=1) + ia - ml.raw_A)))
    err_b = float(np.max(np.abs(cb.sum(axis=1) + ib - ml.raw_B)))
    log.info("ML attribution errors: A %.2e, B %.2e", err_a, err_b)
    if max(err_a, err_b) > TOL:
        log.error("ML attribution identity violated")
        return 1
    comp_a = to_components(ca, comp_of)
    comp_b = to_components(cb, {c: c for c in COMPONENTS})

    # ---- PU bagging: integrated gradients from the declared reference, averaged over members -------------
    model_pu = joblib.load(OUT / "models/model_PUBAG.joblib")
    if list(model_pu.feature_names_) != cols_a:
        raise RuntimeError("model_PUBAG feature schema differs from configs/features.yaml ML columns")
    cpu, ref_pu = ensemble_integrated_gradients(
        model_pu.members_, feats[cols_a].to_numpy("float64"), model_pu.reference_, cols_a
    )
    err_pu = float(np.max(np.abs(cpu.sum(axis=1) + ref_pu - ml.raw_PUBAG)))
    log.info("PU bagging IG completeness error %.2e", err_pu)
    if err_pu > TOL:
        log.error("PU bagging attribution identity violated")
        return 1
    comp_pu = to_components(cpu, comp_of)
    val_meta_early = json.loads((OUT / "validation_meta.json").read_text(encoding="utf-8"))
    if val_meta_early.get("served_model", "baseline") != "baseline":
        # The serving layer (API score, drivers, targets) is built around the baseline; switching the served
        # model is an architectural change that needs explicit approval:
        # stop loudly instead of mislabelling.
        log.error(
            "selection protocol chose %s; serving switch not implemented - see reports/validation.md",
            val_meta_early["served_model"],
        )
        return 1

    # ---- coverage / reliability ---------------------------------------------------------------------------
    t = pd.DataFrame(
        {
            "cell_id": grid.cell_id,
            "row": grid.row,
            "col": grid.col,
            "lon": grid.lon,
            "lat": grid.lat,
            "x": grid.x,
            "y": grid.y,
        }
    )
    miss_cols = [feature_column(e) for e in feature_entries(fcfg) if e.get("missing") == "zero_is_missing"]
    t["missing_layers"] = feats[miss_cols].isna().apply(lambda r: ",".join(r.index[r]), axis=1)
    t["thin_layers"] = thin_layers(
        pts, fcfg, ecfg["coverage"]["thin_categories"], ecfg["coverage"]["thin_score_share"]
    )
    t["footprint_frac"] = feats.footprint_frac
    xy = grid[["x", "y"]].to_numpy()
    pos_xy = grid.loc[grid.cell_id.isin(strict.cell_id), ["x", "y"]].to_numpy()
    t["dist_iocg_km"] = cKDTree(pos_xy).query(xy)[0] / 1000.0
    kx, ky = spec.lonlat_to_xy(known.lon.to_numpy(), known.lat.to_numpy())
    t["dist_known_km"] = cKDTree(np.column_stack([kx, ky])).query(xy)[0] / 1000.0
    t["offshore"] = offshore_mask(grid.lon.to_numpy(), grid.lat.to_numpy(), places)

    # ---- scores --------------------------------------------------------------------------------------------
    t["score"] = base.score
    t["percentile"] = base.percentile
    for c in COMPONENTS:
        t[f"comp_{c}"] = base[f"comp_{c}"]
        t[f"ded_{c}"] = ded[f"ded_{c}"]
        t[f"gain_{c}"] = gains[f"gain_{c}"]
    for c in pts.columns:
        t[f"pts_{c}"] = pts[c].astype("float32")
        t[f"val_{c}"] = feats[c].astype("float32")
    t["pct_A"], t["pct_B"] = ml.score_A, ml.score_B
    t["logit_A"], t["logit_B"] = ml.raw_A, ml.raw_B
    for c in COMPONENTS:
        t[f"A_{c}"] = comp_a[c].to_numpy()
        t[f"B_{c}"] = comp_b[c].to_numpy()
    t["pct_std"] = unc.pct_std
    t["pct_p10_p90"] = unc.pct_p10_p90_width
    t["top10_share"] = unc.top10_share
    t = t.copy()  # defragment after the per-layer inserts above (pandas PerformanceWarning)
    t["pct_PUBAG"], t["logit_PUBAG"] = ml.score_PUBAG, ml.raw_PUBAG
    t["pubag_std_logodds"], t["pubag_pct_std"] = ml.pubag_std_logodds, ml.pubag_pct_std
    puc = {f"PUBAG_{c}": comp_pu[c].to_numpy() for c in COMPONENTS}
    for c in cols_a:  # layer-level PU contributions (missing-indicator columns folded into their layer)
        v = cpu[c] + (cpu[f"missing_{c}"] if f"missing_{c}" in cpu else 0.0)
        puc[f"puc_{c}"] = v.to_numpy(dtype="float32")
    t = pd.concat([t, pd.DataFrame(puc, index=t.index)], axis=1)  # one insert: avoids frame fragmentation
    for c in ga.columns[1:]:
        t[c] = ga[c].astype("float32")
    flags = build_flags(t, ecfg)
    for f in flags.columns:
        t[f"flag_{f}"] = flags[f]
    t["confidence"] = confidence(flags)
    t.to_parquet(OUT / "cell_table.parquet", index=False)

    # ---- manifest + summary -----------------------------------------------------------------------
    base_hash = hashlib.sha256(json.dumps(fcfg["baseline"], sort_keys=True).encode()).hexdigest()[:8]
    val_meta = json.loads((OUT / "validation_meta.json").read_text(encoding="utf-8"))
    conf_counts = t.confidence.value_counts().reindex(LEVELS, fill_value=0).to_dict()
    manifest = {
        "created_utc": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
        "model_versions": {
            "baseline": f"baseline-{base_hash}",
            "model_A": f"modelA-C{val_meta['model_A_C']}-{sha(OUT / 'models/model_A.joblib')[:8]}",
            "model_B": f"modelB-{sha(OUT / 'models/model_B.joblib')[:8]}",
            "model_PUBAG": f"modelPUBAG-C{model_pu.C:g}-n{model_pu.n_estimators}-"
            f"{sha(OUT / 'models/model_PUBAG.joblib')[:8]}",
        },
        "primary_score": "baseline",
        "floor_score": s_floor,
        "intercepts": {"model_A": ia, "model_B": ib, "model_PUBAG": ref_pu},
        "attribution": {
            "model_A": "coef x standardised feature vs the training-mean cell; sum + intercept = log-odds",
            "model_B": "coef x standardised log(component) vs the training-mean cell; sum + intercept = "
            "log-odds",
            "model_PUBAG": "integrated gradients from the declared reference cell (median of all valid "
            "cells), "
            "averaged over members; sum + reference value (intercepts.model_PUBAG) = mean member log-odds",
        },
        "identity_max_error": {
            "deductions": err_ded,
            "gains": err_gain,
            "layer_points": err_pts,
            "model_A": err_a,
            "model_B": err_b,
            "model_PUBAG": err_pu,
        },
        "n_cells": len(t),
        "confidence_counts": {k: int(v) for k, v in conf_counts.items()},
        "flag_counts": {f: int(flags[f].sum()) for f in flags.columns},
        "files": {"cell_table.parquet": sha(OUT / "cell_table.parquet")},
        "validation": validation_block(val_meta),
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    q8 = t[(t.percentile >= 90) & (t.confidence == "low") & ~t.offshore & (t.flag_thin | t.flag_missing)]
    q8 = q8.sort_values("score", ascending=False)[
        ["cell_id", "lon", "lat", "score", "percentile", "missing_layers", "thin_layers", "confidence"]
    ].head(10)
    lines = [
        "# Explanations & reliability summary",
        "",
        f"{len(t):,} cells. Exact identities (max |error|): deductions {err_ded:.1e}, layer points "
        f"{err_pts:.1e} (score = {s_floor:g} floor + layer points = 100 - deductions); Model A {err_a:.1e}, "
        f"Model B {err_b:.1e} (contributions + intercept = log-odds); PU bagging {err_pu:.1e} "
        "(integrated gradients + reference value = mean member log-odds).",
        "",
        "## Confidence levels",
        "",
        *md_table(pd.DataFrame([conf_counts])),
        "",
        "## Flag counts (cells)",
        "",
        *md_table(pd.DataFrame([manifest["flag_counts"]])),
        "",
        "Offshore = approximate hand-drawn Gulf polygon (configs/places.yaml), not data-derived.",
        "",
        "## Candidate cells for acceptance Q8 (score >= p90, confidence low, thin or missing, onshore)",
        "",
        *(md_table(q8.round(3)) if len(q8) else ["none"]),
    ]
    (REPORTS_DIR / "explanations_summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    log.info("cell table: %d cells; confidence %s; flags %s", len(t), conf_counts, manifest["flag_counts"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
