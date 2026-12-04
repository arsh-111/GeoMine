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
    score,
    select_C,
    training_rows,
)
from src.models.spatial_cv import (  # noqa: E402
    assign_folds,
    block_ids,
    district_split,
    fold_of_cells,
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
    return {"A": xa, "B": xb, "GBDT": xa}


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


def run_cv(kinds, X, fold, ctx, cv) -> tuple[dict, dict]:
    oof, det = {}, {}
    for k in kinds:
        t = time.time()
        oof[k], det[k] = cross_validated_scores(k, X[k], fold, ctx, cv)
        log.info("CV %s done in %.0f s", k, time.time() - t)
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
        for k in ("A", "B"):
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
    oof, det = run_cv(["A", "B", "GBDT"], X, fold, ctx, cv)
    fixed = {"baseline": df.score.to_numpy(), **{k: df[c].to_numpy() for k, c in GA.items()}}
    methods = {
        "baseline": fixed["baseline"],
        "model_A": oof["A"],
        "model_B": oof["B"],
        "GBDT": oof["GBDT"],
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
    oof25, det25 = run_cv(["A", "B"], X, fold, ctx25, cv)
    rfold = random_folds(len(y), cv["folds"]["k"], cv["seed"])
    ctx_r = TrainContext(y=y, xy=xy, blocks=blocks, exclusion_m=ctx.exclusion_m, buffer_m=0, seed=cv["seed"])
    oofr, detr = run_cv(["A", "B"], X, rfold, ctx_r, cv)
    district = district_transfer(df, X, ctx, cv)

    extra = {
        "model_A (25 km buffer)": pooled_ranks(oof25["A"], fold, y),
        "model_B (25 km buffer)": pooled_ranks(oof25["B"], fold, y),
        "model_A (RANDOM CV, contrast)": pooled_ranks(oofr["A"], rfold, y),
        "model_B (RANDOM CV, contrast)": pooled_ranks(oofr["B"], rfold, y),
    }

    # --- final refit on all data (map product; metrics never come from this) -----------------------------
    allc = np.ones(len(y), bool)
    C_final, inner = select_C(X["A"], allc, ctx, cv["model_a"]["C_grid"], cv["model_a"]["inner_folds"])
    rows = training_rows(allc, ctx)
    final_a = pipeline_a(C_final).fit(X["A"][rows], y[rows])
    final_b = pipeline_b(cv["model_b"]["C"]).fit(X["B"][rows], y[rows])
    (OUT / "models").mkdir(parents=True, exist_ok=True)
    joblib.dump(final_a, OUT / "models/model_A.joblib")
    joblib.dump(final_b, OUT / "models/model_B.joblib")
    ml = pd.DataFrame({"cell_id": df.cell_id})
    for k, m in [("A", final_a), ("B", final_b)]:
        ml[f"raw_{k}"] = score(m, X[k])
        ml[f"score_{k}"] = 100.0 * pd.Series(ml[f"raw_{k}"]).rank(method="max", pct=True)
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

    # figures
    fig_dir = REPORTS_DIR / "figures"
    fig_dir.mkdir(exist_ok=True)
    fig, ax = plt.subplots(figsize=(6.5, 5))
    styles = {
        "baseline": ("#1b9e77", "-"),
        "model_A": ("#d95f02", "-"),
        "model_B": ("#7570b3", "-"),
        "GBDT": ("#e7298a", ":"),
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
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    return 0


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
    head = metrics.iloc[:6]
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
        *md_table(metrics.iloc[6:].dropna(axis=1, how="all")),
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
