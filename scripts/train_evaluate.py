"""Phase 3: spatial-CV training and evaluation of baseline, Model A, Model B, GBDT and both GA maps.

Outputs
  data/outputs/oof_scores.parquet      out-of-fold ranking scores + fold ids (all methods)
  data/outputs/ml_scores.parquet       final Model A / B refit on all positives -> 0-100 regional percentile
  data/outputs/models/*.joblib         fitted final models
  reports/validation.md, reports/validation_metrics.csv, reports/validation_paired.csv,
  reports/validation_folds.csv, reports/figures/{success_rate_curves,folds}.png
Usage: python scripts/train_evaluate.py
"""

from __future__ import annotations

import json
import logging
import sys
import time
from pathlib import Path

import joblib
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.features.build_features import ml_feature_columns  # noqa: E402
from src.features.layer_audit import feature_entries  # noqa: E402
from src.models.baseline import COMPONENTS  # noqa: E402
from src.models.evaluate import (  # noqa: E402
    block_bootstrap,
    metric_row,
    paired_differences,
    positive_ranks,
    success_curve,
    within_group_percentile,
)
from src.models.pu_logistic import (  # noqa: E402
    TrainContext,
    cross_validated_scores,
    fit_model,
    pipeline_a,
    pipeline_b,
    pubag,
    score,
    select_C,
    training_rows,
)
from src.models.selection import (  # noqa: E402
    bootstrap_mean_fold_auc,
    mean_fold_auc,
    per_positive_fold_u,
    select_model,
)
from src.models.spatial_cv import (  # noqa: E402
    assign_folds,
    block_ids,
    district_split,
    fold_of_cells,
    make_splits,
    random_folds,
    within_distance,
)
from src.utils.config import REPO_ROOT, REPORTS_DIR, load_yaml  # noqa: E402
from src.utils.report import md_table  # noqa: E402

log = logging.getLogger("train_evaluate")
PROC, OUT = REPO_ROOT / "data/processed", REPO_ROOT / "data/outputs"
GA = {"GA_comprehensive": "ga_IOCG_Final", "GA_coverage": "ga_IOCG_C"}


def load_tables() -> tuple[pd.DataFrame, dict]:
    """One row per valid cell (grid order) with features, baseline, GA reference and the label."""
    grid = pd.read_parquet(PROC / "grid.parquet")
    feats = pd.read_parquet(PROC / "features.parquet")
    base = pd.read_parquet(OUT / "baseline_scores.parquet")
    ga = pd.read_parquet(PROC / "ga_reference.parquet", columns=["cell_id", *GA.values()])
    lab = pd.read_parquet(PROC / "labels_strict.parquet")
    df = (
        grid.merge(feats.drop(columns=["row", "col"], errors="ignore"), on="cell_id", validate="1:1")
        .merge(base[["cell_id", "score", *[f"comp_{c}" for c in COMPONENTS]]], on="cell_id", validate="1:1")
        .merge(ga, on="cell_id", validate="1:1")
    )
    if len(df) != len(grid):
        raise RuntimeError("table join lost cells")
    df["label"] = df.cell_id.isin(lab.cell_id).astype(int)  # NB: "y" is the Albers coordinate
    if df.label.sum() != lab.cell_id.nunique():
        raise RuntimeError("some label cells are not valid grid cells")
    names = dict(zip(lab.cell_id, lab.deposits, strict=True))
    return df, names


def model_inputs(df: pd.DataFrame, fcfg: dict) -> dict[str, np.ndarray]:
    xa = df[ml_feature_columns(fcfg)].to_numpy(dtype="float64")
    xb = np.log(df[[f"comp_{c}" for c in COMPONENTS]].to_numpy(dtype="float64"))
    return {"A": xa, "B": xb, "GBDT": xa, "PUBAG": xa, "PUBAG_nested": xa}


def peak_rss_mb() -> float | None:
    try:
        import resource  # POSIX only (the pipeline runs in Docker)

        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    except ImportError:
        return None


def split_checks(fold: np.ndarray, blocks: np.ndarray, xy: np.ndarray, buffer_m: float, y) -> list[dict]:
    """Verify, per outer split: no shared cell or block between train and test, min train-test distance
    > buffer, positives on each side."""
    from scipy.spatial import cKDTree

    rows = []
    for sp in make_splits(fold, xy, buffer_m):
        d = cKDTree(xy[sp.test]).query(xy[sp.train])[0]
        rows.append(
            {
                "fold": sp.fold,
                "shared_cells": int((sp.train & sp.test).sum()),
                "shared_blocks": len(set(blocks[sp.train]) & set(blocks[sp.test])),
                "min_train_test_km": round(float(d.min()) / 1000, 3),
                "buffer_ok": bool(d.min() > buffer_m),
                "n_train_pos": int(y[sp.train].sum()),
                "n_test_pos": int(y[sp.test].sum()),
            }
        )
    return rows


def pooled_ranks(scores: np.ndarray, fold: np.ndarray, y: np.ndarray) -> pd.DataFrame:
    """Within-fold percentile makes scores from different fold models comparable, then pool."""
    return positive_ranks(within_group_percentile(scores, fold), y)


def per_fold_metrics(scores: np.ndarray, fold: np.ndarray, y: np.ndarray, fracs) -> list[dict]:
    rows = []
    for f in np.unique(fold):
        m = fold == f
        if y[m].sum():
            rows.append({"fold": int(f), **metric_row(positive_ranks(scores[m], y[m]), fracs)})
    return rows


CV_SECONDS: dict[str, float] = {}  # main-run CV wall time per model kind (protocol resource check)


def run_cv(kinds, X, fold, ctx, cv, tag: str = "") -> tuple[dict, dict]:
    oof, det = {}, {}
    for k in kinds:
        t = time.time()
        oof[k], det[k] = cross_validated_scores(k, X[k], fold, ctx, cv)
        CV_SECONDS[k + tag] = time.time() - t
        log.info("CV %s%s done in %.0f s", k, tag, CV_SECONDS[k + tag])
    return oof, det


def district_transfer(df, X, ctx, cv) -> pd.DataFrame:
    """Leave-one-district-out (labelled extra test): train on one half, evaluate on the other."""
    d = district_split(df.lon.to_numpy(), cv["district_split"]["lon"])
    rows = []
    for test_d, name in [(0, "Tennant Creek (west)"), (1, "Cloncurry-Mount Isa (east)")]:
        test = d == test_d
        near = np.zeros(len(d), bool)
        near[~test] = within_distance(ctx.xy[~test], ctx.xy[test], ctx.buffer_m)
        train = ~test & ~near
        y = ctx.y[test]
        res = {"test_district": name, "n_test_pos": int(y.sum()), "n_train_pos": int(ctx.y[train].sum())}
        for k in ("A", "B", "PUBAG"):
            m, det = fit_model(k, X[k], train, ctx, cv)
            r = metric_row(positive_ranks(score(m, X[k][test]), y), [0.10])
            res[f"{k}_auc"], res[f"{k}_capture@10"] = r["auc"], r["capture@10"]
        for name_, col in [("baseline", "score"), *GA.items()]:
            r = metric_row(positive_ranks(df[col].to_numpy()[test], y), [0.10])
            res[f"{name_}_auc"], res[f"{name_}_capture@10"] = r["auc"], r["capture@10"]
        rows.append(res)
    return pd.DataFrame(rows)


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    cv, fcfg = load_yaml("cv"), load_yaml("features")
    fracs = cv["evaluation"]["area_fractions"]
    df, names = load_tables()
    y = df.label.to_numpy()
    xy = df[["x", "y"]].to_numpy()
    blocks = block_ids(df.row.to_numpy(), df.col.to_numpy(), cv["blocks"]["size_m"] // 2000)
    fold = fold_of_cells(blocks, assign_folds(blocks, y, cv["folds"]["k"], cv["seed"]))
    ctx = TrainContext(
        y=y,
        xy=xy,
        blocks=blocks,
        exclusion_m=cv["background"]["exclusion_m"],
        buffer_m=cv["buffer_m"],
        seed=cv["seed"],
    )
    X = model_inputs(df, fcfg)
    log.info(
        "cells=%d positives=%d folds positives=%s", len(df), y.sum(), np.bincount(fold, weights=y).tolist()
    )

    # --- main spatial CV ---------------------------------------------------------------------------------
    checks = split_checks(fold, blocks, xy, ctx.buffer_m, y)
    if not all(c["buffer_ok"] and not c["shared_cells"] and not c["shared_blocks"] for c in checks):
        raise RuntimeError(f"spatial split check failed: {checks}")
    oof, det = run_cv(["A", "B", "GBDT", "PUBAG"], X, fold, ctx, cv)
    fixed = {"baseline": df.score.to_numpy(), **{k: df[c].to_numpy() for k, c in GA.items()}}
    methods = {
        "baseline": fixed["baseline"],
        "model_A": oof["A"],
        "model_B": oof["B"],
        "GBDT": oof["GBDT"],
        "model_PUBAG": oof["PUBAG"],
        "GA_comprehensive": fixed["GA_comprehensive"],
        "GA_coverage": fixed["GA_coverage"],
    }
    ranks = {m: pooled_ranks(s, fold, y) for m, s in methods.items()}
    point = {m: metric_row(r, fracs) for m, r in ranks.items()}
    pos_blocks = blocks[y == 1]
    boot = block_bootstrap(
        ranks, pos_blocks, fracs, cv["evaluation"]["bootstrap_reps"], cv["seed"], cv["evaluation"]["ci"]
    )
    pairs = [
        ("model_A", "baseline"),
        ("model_A", "GA_comprehensive"),
        ("model_A", "GA_coverage"),
        ("model_B", "baseline"),
        ("model_A", "model_B"),
        ("GBDT", "model_A"),
        ("model_PUBAG", "baseline"),
        ("model_PUBAG", "model_A"),
        ("model_PUBAG", "GA_comprehensive"),
        ("baseline", "GA_comprehensive"),
        ("baseline", "GA_coverage"),
    ]
    paired = paired_differences(boot, pairs, point, cv["evaluation"]["ci"])
    g = paired.query("comparison == 'GBDT - model_A' and metric == 'capture@10'").iloc[0]
    gbdt_kept = bool(g.lo > 0)
    log.info("GBDT vs A capture@10 diff %.3f [%.3f, %.3f] -> kept=%s", g.estimate, g.lo, g.hi, gbdt_kept)

    # --- sensitivity / contrast runs ---------------------------------------------------------------------
    ctx25 = TrainContext(
        y=y,
        xy=xy,
        blocks=blocks,
        exclusion_m=ctx.exclusion_m,
        buffer_m=cv["buffer_sensitivity_m"],
        seed=cv["seed"],
    )
    oof25, det25 = run_cv(["A", "B", "PUBAG"], X, fold, ctx25, cv, tag="_25km")
    rfold = random_folds(len(y), cv["folds"]["k"], cv["seed"])
    ctx_r = TrainContext(y=y, xy=xy, blocks=blocks, exclusion_m=ctx.exclusion_m, buffer_m=0, seed=cv["seed"])
    oofr, detr = run_cv(["A", "B", "PUBAG"], X, rfold, ctx_r, cv, tag="_random")
    district = district_transfer(df, X, ctx, cv)

    # exploratory PU variants (never select the served model; protocol §5)
    explo, explo_det = {}, {}
    if cv["pu_bagging"].get("nested"):
        o, d = run_cv(["PUBAG_nested"], X, fold, ctx, cv)
        explo["model_PUBAG nested C (inner spatial CV)"], explo_det["nested"] = o["PUBAG_nested"], d
    for c_ in cv["pu_bagging"]["sensitivity_C"]:
        cfg_c = {**cv, "pu_bagging": {**cv["pu_bagging"], "C": c_}}
        o, _ = cross_validated_scores("PUBAG", X["PUBAG"], fold, ctx, cfg_c)
        explo[f"model_PUBAG C={c_} (EXPLORATORY)"] = o

    extra = {
        "model_A (25 km buffer)": pooled_ranks(oof25["A"], fold, y),
        "model_B (25 km buffer)": pooled_ranks(oof25["B"], fold, y),
        "model_PUBAG (25 km buffer)": pooled_ranks(oof25["PUBAG"], fold, y),
        "model_A (RANDOM CV, contrast)": pooled_ranks(oofr["A"], rfold, y),
        "model_B (RANDOM CV, contrast)": pooled_ranks(oofr["B"], rfold, y),
        "model_PUBAG (RANDOM CV, contrast)": pooled_ranks(oofr["PUBAG"], rfold, y),
        **{k: pooled_ranks(v, fold, y) for k, v in explo.items()},
    }

    # --- final refit on all data (map product; metrics never come from this) -----------------------------
    final_a, final_b, final_pu, C_final, inner, fit_s = fit_final_models(X, y, ctx, cv, fcfg)
    (OUT / "models").mkdir(parents=True, exist_ok=True)
    joblib.dump(final_a, OUT / "models/model_A.joblib")
    joblib.dump(final_b, OUT / "models/model_B.joblib")
    joblib.dump(final_pu, OUT / "models/model_PUBAG.joblib")
    ml = pd.DataFrame({"cell_id": df.cell_id})
    for k, m in [("A", final_a), ("B", final_b), ("PUBAG", final_pu)]:
        ml[f"raw_{k}"] = score(m, X[k])
        ml[f"score_{k}"] = 100.0 * pd.Series(ml[f"raw_{k}"]).rank(method="max", pct=True)
    members = final_pu.member_scores(X["PUBAG"])
    ml["pubag_std_logodds"] = members.std(axis=0)
    member_pct = np.stack([100.0 * pd.Series(s).rank(method="max", pct=True).to_numpy() for s in members])
    ml["pubag_pct_std"] = member_pct.std(axis=0)
    ml.to_parquet(OUT / "ml_scores.parquet", index=False)
    feat_names = ml_feature_columns(fcfg)
    imp_names = [f"missing_{feat_names[i]}" for i in final_a.named_steps["impute"].indicator_.features_]
    coefs = pd.DataFrame({"feature": feat_names + imp_names, "coef_std": final_a.named_steps["lr"].coef_[0]})
    coefs = coefs.reindex(coefs.coef_std.abs().sort_values(ascending=False).index)
    coef_b = dict(zip(COMPONENTS, final_b.named_steps["lr"].coef_[0].round(3).tolist(), strict=True))

    # --- outputs -----------------------------------------------------------------------------------------
    oof_df = pd.DataFrame(
        {
            "cell_id": df.cell_id,
            "fold": fold,
            "block": blocks,
            "label": y,
            "random_fold": rfold,
            **{f"oof_{k}": v for k, v in oof.items()},
            **{f"oof25_{k}": v for k, v in oof25.items()},
            **{f"oofrandom_{k}": v for k, v in oofr.items()},
        }
    )
    oof_df.to_parquet(OUT / "oof_scores.parquet", index=False)

    ci = boot.pivot(index="method", columns="metric", values=["lo", "hi"])
    table = []
    for m, r in point.items():
        row = {"method": m, "n_pos_cells": r["n_pos"]}
        for met in ["auc", *[f"capture@{int(round(x * 100))}" for x in fracs]]:
            row[met] = round(r[met], 3)
            row[f"{met}_ci"] = f"[{ci.loc[m, ('lo', met)]:.2f}, {ci.loc[m, ('hi', met)]:.2f}]"
        table.append(row)
    for m, r in extra.items():
        mr = metric_row(r, fracs)
        table.append(
            {
                "method": m,
                "n_pos_cells": mr["n_pos"],
                **{k: round(v, 3) for k, v in mr.items() if k != "n_pos"},
            }
        )
    metrics = pd.DataFrame(table)
    metrics.to_csv(REPORTS_DIR / "validation_metrics.csv", index=False)
    paired.round(4).to_csv(REPORTS_DIR / "validation_paired.csv", index=False)

    fold_rows = []
    for m, s in methods.items():
        for r in per_fold_metrics(s, fold, y, fracs):
            fold_rows.append(
                {"method": m, **{k: (round(v, 3) if isinstance(v, float) else v) for k, v in r.items()}}
            )
    folds_df = pd.DataFrame(fold_rows)
    folds_df.to_csv(REPORTS_DIR / "validation_folds.csv", index=False)
    fold_det = pd.DataFrame([{k: v for k, v in d.items() if k != "inner_auc"} for d in det["A"]])
    fold_det25 = pd.DataFrame([{k: v for k, v in d.items() if k != "inner_auc"} for d in det25["A"]])
    fold_det_pu = pd.DataFrame([{k: v for k, v in d.items() if k != "inner_auc"} for d in det["PUBAG"]])

    # --- model selection (docs/model_selection_protocol.md; thresholds from configs/cv.yaml) -------------
    pos_fold = fold[y == 1]
    sel_methods = ["baseline", "model_A", "model_B", "model_PUBAG", "GA_comprehensive", "GA_coverage"]
    us = {m: per_positive_fold_u(methods[m], fold, y) for m in sel_methods}
    draws = bootstrap_mean_fold_auc(us, pos_fold, pos_blocks, cv["evaluation"]["bootstrap_reps"], cv["seed"])
    rss = peak_rss_mb()
    train_s = {
        "baseline": None,
        "model_A": CV_SECONDS["A"] + fit_s["A"],
        "model_B": CV_SECONDS["B"],
        "model_PUBAG": CV_SECONDS["PUBAG"] + fit_s["PUBAG"],
    }
    summary = {}
    for m in sel_methods:
        f = folds_df[folds_df.method == m]
        summary[m] = {
            "mean_fold_auc": mean_fold_auc(us[m], pos_fold),
            "fold_aucs": f.auc.tolist(),
            "worst_fold_auc": float(f.auc.min()),
            "capture@10": point[m]["capture@10"],
            "n_pos": point[m]["n_pos"],
            "n_pos_expected": int(y.sum()),
            "train_s": train_s.get(m),
            "peak_rss_mb": rss,
        }
    selection = select_model(summary, draws, cv["selection"], cv["evaluation"]["ci"])
    a_ = (1 - cv["evaluation"]["ci"]) / 2
    for m in sel_methods:
        summary[m]["mean_fold_auc_ci"] = [
            float(np.quantile(draws[m], a_)),
            float(np.quantile(draws[m], 1 - a_)),
        ]
    log.info("selection: %s (changed=%s)", selection["selected"], selection["changed"])
    explo_rows = []
    for name, s in {**{"model_PUBAG (C=1, headline)": oof["PUBAG"]}, **explo}.items():
        u = per_positive_fold_u(s, fold, y)
        f = pd.DataFrame(per_fold_metrics(s, fold, y, fracs))
        explo_rows.append(
            {
                "variant": name,
                "mean_fold_auc": round(mean_fold_auc(u, pos_fold), 3),
                "worst_fold_auc": round(float(f.auc.min()), 3),
                **{k: round(v, 3) for k, v in metric_row(pooled_ranks(s, fold, y), fracs).items()},
            }
        )
    nested_C = [d["C"] for d in explo_det.get("nested", {}).get("PUBAG_nested", [])]
    write_model_card(final_a, final_b, final_pu, C_final, cv, fcfg, summary, selection, point, fold_det_pu)

    plot_success_curves(methods, fold, y, point, fracs)
    plot_folds(xy, fold, y)

    write_report(
        metrics,
        paired,
        folds_df,
        fold_det,
        fold_det25,
        district,
        coefs,
        coef_b,
        C_final,
        inner,
        gbdt_kept,
        g,
        y,
        np.bincount(fold, weights=y),
        len(np.unique(pos_blocks)),
        cv,
    )
    append_upgrade_report(summary, selection, checks, fold_det_pu, explo_rows, nested_C, cv, rss)
    (OUT / "validation_meta.json").write_text(
        json.dumps(
            {
                "n_positive_cells": int(y.sum()),
                "n_deposits": int(sum(len(v.split("; ")) for v in names.values())),
                "folds": cv["folds"]["k"],
                "block_km": cv["blocks"]["size_m"] / 1000,
                "buffer_km": cv["buffer_m"] / 1000,
                "model_A_C": C_final,
                "gbdt_kept": gbdt_kept,
                "headline": {m: {k: round(v, 4) for k, v in point[m].items()} for m in point},
                "mean_fold_auc": {m: round(s["mean_fold_auc"], 4) for m, s in summary.items()},
                "fold_summary": summary,
                "selection": selection,
                "served_model": selection["selected"],
                "split_checks": checks,
                "pu_bagging": {**cv["pu_bagging"], "nested_C_per_fold": nested_C},
                "cv_seconds": {k: round(v, 1) for k, v in CV_SECONDS.items()},
                "peak_rss_mb": rss,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    return 0


def fit_final_models(X: dict[str, np.ndarray], y: np.ndarray, ctx: TrainContext, cv: dict, fcfg: dict):
    """Refit A, B and PU bagging on ALL cells for the map product (never used for metrics).

    Model A's C is chosen again by inner spatial CV, now over all blocks. Returns
    (model A, model B, PU bagging, chosen C, inner-CV AUC per C, fit seconds).
    """
    allc = np.ones(len(y), bool)
    t_fit = time.time()
    C_final, inner = select_C(X["A"], allc, ctx, cv["model_a"]["C_grid"], cv["model_a"]["inner_folds"])
    rows = training_rows(allc, ctx)
    final_a = pipeline_a(C_final).fit(X["A"][rows], y[rows])
    fit_s = {"A": time.time() - t_fit}
    final_b = pipeline_b(cv["model_b"]["C"]).fit(X["B"][rows], y[rows])
    t_fit = time.time()
    final_pu = pubag(cv, cv["seed"]).fit(X["PUBAG"][rows], y[rows])
    final_pu.feature_names_ = ml_feature_columns(fcfg)
    # declared, label-free integrated-gradients reference: column-wise median of all valid cells
    final_pu.reference_ = np.nanmedian(X["PUBAG"], axis=0)
    fit_s["PUBAG"] = time.time() - t_fit
    return final_a, final_b, final_pu, C_final, inner, fit_s


def plot_success_curves(methods: dict, fold: np.ndarray, y: np.ndarray, point: dict, fracs) -> None:
    """reports/figures/success_rate_curves.png: capture share vs area share for every method (incl. GA)."""
    fig_dir = REPORTS_DIR / "figures"
    fig_dir.mkdir(exist_ok=True)
    fig, ax = plt.subplots(figsize=(6.5, 5))
    styles = {
        "baseline": ("#1b9e77", "-"),
        "model_A": ("#d95f02", "-"),
        "model_B": ("#7570b3", "-"),
        "GBDT": ("#e7298a", ":"),
        "model_PUBAG": ("#e6ab02", "-."),
        "GA_comprehensive": ("#444444", "--"),
        "GA_coverage": ("#999999", "--"),
    }
    for m, s in methods.items():
        xs, cs = success_curve(within_group_percentile(s, fold), y)
        ax.plot(
            xs * 100,
            cs * 100,
            color=styles[m][0],
            ls=styles[m][1],
            label=f"{m} (cap@10 {point[m]['capture@10']:.2f})",
        )
    ax.plot([0, 100], [0, 100], color="#bbbbbb", lw=0.8, label="random")
    for x in fracs:
        ax.axvline(x * 100, color="#eeeeee", lw=0.8, zorder=0)
    ax.set(
        xlabel="% of area (cells ranked by score, within fold)",
        ylabel="% of known IOCG deposit cells captured",
        title=f"Success-rate curves, spatial 5-fold CV (n={int(y.sum())} cells)",
        xlim=(0, 100),
        ylim=(0, 100),
    )
    ax.legend(fontsize=7, loc="lower right")
    fig.tight_layout()
    fig.savefig(fig_dir / "success_rate_curves.png", dpi=130)
    plt.close(fig)


def plot_folds(xy: np.ndarray, fold: np.ndarray, y: np.ndarray) -> None:
    """reports/figures/folds.png: the spatial fold of every cell; stars mark positive cells."""
    fig_dir = REPORTS_DIR / "figures"
    fig, ax = plt.subplots(figsize=(6.5, 5.6))
    ax.scatter(xy[:, 0] / 1000, xy[:, 1] / 1000, c=fold, cmap="tab10", s=0.3, vmin=0, vmax=9, rasterized=True)
    ax.scatter(xy[y == 1, 0] / 1000, xy[y == 1, 1] / 1000, c="k", marker="*", s=40)
    ax.set(
        xlabel="Albers x (km)",
        ylabel="Albers y (km)",
        title="Spatial folds (50 km blocks); stars = positive cells",
    )
    ax.set_aspect("equal")
    fig.tight_layout()
    fig.savefig(fig_dir / "folds.png", dpi=130)
    plt.close(fig)


def _versions() -> dict:
    import platform

    import scipy
    import sklearn

    return {
        "python": platform.python_version(),
        "numpy": np.__version__,
        "pandas": pd.__version__,
        "scikit-learn": sklearn.__version__,
        "scipy": scipy.__version__,
        "joblib": joblib.__version__,
    }


def _git_commit() -> str:
    import subprocess

    try:
        return (
            subprocess.run(
                ["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, capture_output=True, text=True, timeout=10
            ).stdout.strip()
            or "unknown"
        )
    except (OSError, subprocess.SubprocessError):
        return "unknown (git not available in this environment)"


def _lr_features(pipe, names: list[str]) -> list[str]:
    ind = pipe.named_steps.get("impute")
    return names + ([f"missing_{names[i]}" for i in ind.indicator_.features_] if ind is not None else [])


def write_model_card(final_a, final_b, final_pu, C_final, cv, fcfg, summary, selection, point, fold_det_pu):
    """data/outputs/models/model_card.json: schema, parameters, provenance and validation per model."""
    import datetime as dt

    names = ml_feature_columns(fcfg)
    dl = REPORTS_DIR / "download_manifest.json"
    data = (
        [{k: d.get(k) for k in ("key", "url", "sha256", "bytes")} for d in json.loads(dl.read_text())]
        if dl.is_file()
        else "reports/download_manifest.json missing"
    )
    grid = load_yaml("grid")
    card = {
        "created_utc": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
        "git_commit": _git_commit(),
        "library_versions": _versions(),
        "datasets": data,
        "grid": {"crs": grid["crs"], "cell_size_m": grid["cell_size_m"], "source_crs": grid["source_crs"]},
        "labels": {
            "definition": "strict IOCG (configs/deposit_classes.yaml)",
            "n_positive_cells": summary["baseline"]["n_pos_expected"],
            "unlabelled": "background, never confirmed negatives",
        },
        "feature_schema": {
            "ml_features_ordered": names,
            "dropped_duplicates": [e["layer"] for e in feature_entries(fcfg) if e.get("duplicate_of")],
            "scale": "GA 0..1000 -> 0..1 cell means; D3/P3 value 0 = missing (NaN)",
        },
        "models": {
            "model_A": {
                "file": "model_A.joblib",
                "type": "median-impute+indicators -> standardise -> L2 "
                "logistic regression (class_weight=balanced)",
                "C": C_final,
                "C_selection": "inner spatial CV over all blocks (map product only)",
                "inputs_ordered": _lr_features(final_a, names),
                "seed": cv["seed"],
            },
            "model_B": {
                "file": "model_B.joblib",
                "type": "standardise -> logistic regression on log(baseline component scores)",
                "C": cv["model_b"]["C"],
                "inputs_ordered": list(COMPONENTS),
            },
            "model_PUBAG": {
                "file": "model_PUBAG.joblib",
                "class": "src.models.pu_logistic.PUBaggingLR",
                "n_estimators": final_pu.n_estimators,
                "unlabelled_ratio": final_pu.unlabelled_ratio,
                "C": final_pu.C,
                "C_policy": "fixed, declared before experiments",
                "seed": final_pu.seed,
                "member": "pipeline_a (same as Model A)",
                "bag_rows": int(len(final_pu.bags_[0])),
                "score": "mean member decision function (log-odds); ranking value only",
                "disagreement": "std of member log-odds; not calibrated uncertainty",
                "explanation": "integrated gradients from reference_ (exact for linear members), "
                "averaged over members",
                "ig_reference": dict(zip(names, np.round(final_pu.reference_, 6).tolist(), strict=True)),
                "per_fold_training": json.loads(fold_det_pu.to_json(orient="records")),
            },
        },
        "validation": {
            "protocol": "spatial block CV (configs/cv.yaml)",
            "summary": summary,
            "pooled": {m: point[m] for m in point},
        },
        "selection": selection,
        "load": "joblib.load(path) inside this repository's environment (needs src.models.pu_logistic for "
        "PUBAG). Load only trusted files: joblib uses pickle.",
        "limitations": [
            "25 positive cells in 12 positive 50 km blocks, clustered in two districts: wide CIs.",
            "AUC is computed against unlabelled cells, which contain undiscovered deposits.",
            "Scores are relative rankings, not probabilities of discovery.",
            "Full-fit models are map products; validation numbers come only from out-of-fold scores.",
            "Coefficients and contributions are associations, not geological causes.",
        ],
    }
    (OUT / "models/model_card.json").write_text(json.dumps(card, indent=2, default=float), encoding="utf-8")


def append_upgrade_report(summary, selection, checks, fold_det_pu, explo_rows, nested_C, cv, rss) -> None:
    """Append the upgrade sections (PU bagging, protocol outcome) to reports/validation.md."""
    rows = [
        {
            "method": m,
            "mean_fold_auc": round(s["mean_fold_auc"], 3),
            "mean_fold_auc_ci": "[{:.2f}, {:.2f}]".format(*s["mean_fold_auc_ci"]),
            "fold_aucs": ", ".join(f"{a:.3f}" for a in s["fold_aucs"]),
            "worst_fold_auc": round(s["worst_fold_auc"], 3),
            "capture@10": round(s["capture@10"], 3),
            "n_pos": s["n_pos"],
            "train_s": None if s["train_s"] is None else round(s["train_s"], 1),
        }
        for m, s in summary.items()
    ]
    cand = [
        {
            "candidate": c,
            "delta_mean_fold_auc": round(r["delta_mean_fold_auc"], 3),
            "ci_95": "[{:+.3f}, {:+.3f}]".format(*r["ci"]),
            "failed_checks": ", ".join(k for k, v in r["checks"].items() if not v) or "none",
            "qualifies": r["qualifies"],
        }
        for c, r in selection["candidates"].items()
    ]
    p = cv["pu_bagging"]
    lines = [
        "",
        "## Upgrade: PU bagging and model selection (docs/model_selection_protocol.md)",
        "",
        f"PU bagging: {p['n_estimators']} members, each = all training positives + "
        f"{p['unlabelled_ratio']}x as "
        "many PU-background rows (unlabelled cells > 10 km from every training positive, inside the training "
        f"fold), sampled without replacement; member = Model A pipeline with fixed C = {p['C']}. Score = "
        "mean "
        "member log-odds (ranking value, not a probability).",
        "",
        "### Split checks (outer folds)",
        "",
        *md_table(pd.DataFrame(checks)),
        "",
        "### PU bagging folds (training / test positives per fold)",
        "",
        *md_table(fold_det_pu),
        "",
        "### Primary metric: mean of per-fold ROC-AUC (95 % CI: paired block bootstrap)",
        "",
        *md_table(pd.DataFrame(rows)),
        "",
        "### Protocol outcome",
        "",
        *md_table(pd.DataFrame(cand)),
        "",
        f"**Served model: `{selection['selected']}`** "
        f"({'changed' if selection['changed'] else 'incumbent retained'}). Peak RSS of this run: "
        f"{rss if rss is None else round(rss)} MB.",
        "",
        "### Exploratory PU variants (results on outer folds were looked at; cannot select anything)",
        "",
        *md_table(pd.DataFrame(explo_rows)),
        "",
        f"Nested variant: C chosen per outer fold by inner spatial CV over training blocks only: {nested_C}.",
        "",
    ]
    with open(REPORTS_DIR / "validation.md", "a", encoding="utf-8") as fh:
        fh.write("\n".join(lines))


def write_report(
    metrics,
    paired,
    folds_df,
    fold_det,
    fold_det25,
    district,
    coefs,
    coef_b,
    C_final,
    inner,
    gbdt_kept,
    g,
    y,
    fold_pos,
    n_pos_blocks,
    cv,
) -> None:
    head = metrics.iloc[:7]
    lines = [
        "# Phase 3 validation (spatial block CV)",
        "",
        f"{int(y.sum())} positive cells (28 strict IOCG deposits) in {n_pos_blocks} positive 50 km blocks; "
        f"{cv['folds']['k']} folds with positives per fold {fold_pos.astype(int).tolist()}; "
        f"{cv['buffer_m'] / 1000:.0f} km buffer between train and test. Unlabelled cells are "
        "background, not negatives, so AUC is biased (undiscovered deposits sit in the background); "
        "**capture @ area is the primary metric.** Pooled out-of-fold metrics use within-fold "
        "percentiles for every method (same folds, same positives). 95 % CIs: "
        f"{cv['evaluation']['bootstrap_reps']} block-bootstrap resamples of positive blocks. "
        "Scores are relative rankings, not probabilities.",
        "",
        "**GA caveat:** GA's maps were built with knowledge of deposit locations - an optimistic "
        "reference, not a like-for-like competitor. They are never model inputs.",
        "",
        "## Headline (pooled out-of-fold)",
        "",
        *md_table(head),
        "",
        "## Paired differences (same bootstrap resamples)",
        "",
        *md_table(paired.round(3)),
        "",
        "GBDT rule: kept only if the paired capture@10 difference vs Model A has CI lower bound > 0. "
        f"Result: {g.estimate:+.3f} [{g.lo:+.3f}, {g.hi:+.3f}] -> "
        f"**{'kept' if gbdt_kept else 'not kept (negative result)'}**.",
        "",
        "## Sensitivity and contrast",
        "",
        *md_table(metrics.iloc[7:].dropna(axis=1, how="all")),
        "",
        "Random CV is a **contrast only**: cells of the same deposit cluster fall in train and test, "
        "so the gap to spatial CV shows how optimistic non-spatial validation would be.",
        "",
        "## Leave-one-district-out transfer (extra test)",
        "",
        *md_table(district.round(3)),
        "",
        "## Folds (Model A, 10 km buffer)",
        "",
        *md_table(fold_det),
        "",
        "With the 25 km buffer:",
        "",
        *md_table(fold_det25),
        "",
        "## Per-fold metrics (spread)",
        "",
        *md_table(folds_df),
        "",
        "## Final Model A (all data; map product only)",
        "",
        f"C = {C_final} chosen by inner spatial CV (mean inner AUC per C: "
        f"{ {k: round(v, 3) for k, v in inner.items()} }). Standardised coefficients (top 12 by magnitude; "
        "association, not geological causation):",
        "",
        *md_table(coefs.head(12).round(3)),
        "",
        f"Model B coefficients on log(component): {coef_b}.",
        "",
        "![success-rate curves](figures/success_rate_curves.png)",
    ]
    (REPORTS_DIR / "validation.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    sys.exit(main())
