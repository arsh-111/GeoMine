"""AI/ML stretch 1: per-cell uncertainty (Model A refit spread) and component ablations.

Uncertainty
  Model A (C from the final fit) is refitted on (a) each of the 5 spatial-fold training sets and (b)
  ``stretch.uncertainty_refits`` bootstrap resamples of positive 50 km blocks (positives weighted by draw
  count, background unchanged). Per cell: percentile spread (std, p10-p90 width) and the share of refits
  that place it in the top 10 % of the region. Output: data/outputs/uncertainty.parquet.
Ablations (reported only - never used to choose a design; rule 5)
  * Model A without each component's features, same spatial folds and nested C selection.
  * Baseline without each component (geometric mean over the other three) and with epsilon 0.001/0.01/0.05.
  Paired block-bootstrap CIs vs the full model. Output: reports/ablation_uncertainty.md
Usage: python scripts/stretch_uncertainty_ablation.py [--uncertainty-only]  (needs train_evaluate outputs)
"""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.features.build_features import ml_feature_columns  # noqa: E402
from src.models.baseline import COMPONENTS, criterion_of  # noqa: E402
from src.models.evaluate import (  # noqa: E402
    block_bootstrap,
    metric_row,
    paired_differences,
    positive_ranks,
    within_group_percentile,
)
from src.models.pu_logistic import (  # noqa: E402
    TrainContext,
    cross_validated_scores,
    pipeline_a,
    score,
    training_rows,
)
from src.models.spatial_cv import make_splits  # noqa: E402
from src.utils.config import REPO_ROOT, REPORTS_DIR, load_yaml  # noqa: E402
from src.utils.report import md_table  # noqa: E402

log = logging.getLogger("stretch")
PROC, OUT = REPO_ROOT / "data/processed", REPO_ROOT / "data/outputs"


def pct(s: np.ndarray) -> np.ndarray:
    return 100.0 * pd.Series(s).rank(method="average", pct=True).to_numpy()


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    cv, fcfg = load_yaml("cv"), load_yaml("features")
    fracs = cv["evaluation"]["area_fractions"]
    grid = pd.read_parquet(PROC / "grid.parquet")
    feats = pd.read_parquet(PROC / "features.parquet")
    base = pd.read_parquet(OUT / "baseline_scores.parquet")
    oof = pd.read_parquet(OUT / "oof_scores.parquet")
    meta = json.loads((OUT / "validation_meta.json").read_text(encoding="utf-8"))
    df = (
        grid.merge(feats.drop(columns=["row", "col"], errors="ignore"), on="cell_id", validate="1:1")
        .merge(base, on="cell_id", validate="1:1")
        .merge(oof, on="cell_id", validate="1:1")
    )
    y, fold, blocks = df.label.to_numpy(), df.fold.to_numpy(), df.block.to_numpy()
    xy = df[["x", "y"]].to_numpy()
    ctx = TrainContext(
        y=y,
        xy=xy,
        blocks=blocks,
        exclusion_m=cv["background"]["exclusion_m"],
        buffer_m=cv["buffer_m"],
        seed=cv["seed"],
    )
    cols = ml_feature_columns(fcfg)
    X = df[cols].to_numpy(dtype="float64")
    C = meta["model_A_C"]

    # ---------------- per-cell uncertainty ------------------------------------------------------------
    pcts = []
    for sp in make_splits(fold, xy, ctx.buffer_m):
        rows = training_rows(sp.train, ctx)
        pcts.append(pct(score(pipeline_a(C).fit(X[rows], y[rows]), X)))
    rows = training_rows(np.ones(len(y), bool), ctx)
    pos_rows = rows[y[rows] == 1]
    ub = np.unique(blocks[pos_rows])
    rng = np.random.default_rng(cv["seed"])
    for i in range(cv["stretch"]["uncertainty_refits"]):
        draw = rng.choice(ub, size=len(ub), replace=True)
        counts = pd.Series(draw).value_counts()
        w = np.ones(len(rows))
        is_pos = y[rows] == 1
        w[is_pos] = counts.reindex(blocks[rows][is_pos]).fillna(0).to_numpy()
        keep = w > 0
        m = pipeline_a(C).fit(X[rows][keep], y[rows][keep], lr__sample_weight=w[keep])
        pcts.append(pct(score(m, X)))
        if (i + 1) % 10 == 0:
            log.info("uncertainty refit %d/%d", i + 1, cv["stretch"]["uncertainty_refits"])
    P = np.vstack(pcts)
    unc = pd.DataFrame(
        {
            "cell_id": df.cell_id,
            "pct_mean": P.mean(0),
            "pct_std": P.std(0),
            "pct_p10_p90_width": np.percentile(P, 90, axis=0) - np.percentile(P, 10, axis=0),
            "top10_share": (P >= 90).mean(0),
            "n_refits": len(P),
        }
    )
    unc.to_parquet(OUT / "uncertainty.parquet", index=False)
    if "--uncertainty-only" in sys.argv[1:]:  # essential pipeline: explanations need only this file
        log.info("uncertainty.parquet written (%d refits); ablations and report skipped", len(P))
        return 0
    # Diagnostic only (never a feature): does uncertainty grow away from the training districts?
    dist_km = cKDTree(xy[y == 1]).query(xy)[0] / 1000
    bands = pd.cut(dist_km, [-1, 25, 100, 250, 2000], labels=["<25 km", "25-100 km", "100-250 km", ">250 km"])
    unc_band = (
        unc.assign(band=bands)
        .groupby("band", observed=True)
        .agg(
            cells=("pct_std", "size"),
            mean_pct_std=("pct_std", "mean"),
            mean_p10_p90=("pct_p10_p90_width", "mean"),
        )
        .round(2)
        .reset_index()
    )
    top = unc[P.mean(0) >= 90]
    stable_top = float((top.top10_share >= 0.8).mean())

    # ---------------- ablations ---------------------------------------------------------------------
    ranks = {"model_A (full)": positive_ranks(within_group_percentile(df.oof_A.to_numpy(), fold), y)}
    comp_of = {
        c: next(
            comp
            for comp in COMPONENTS
            if any(
                criterion_of(c) == criterion_of(e["ga_criterion"])
                for e in fcfg["components"][comp]["features"]
            )
        )
        for c in cols
    }
    for comp in COMPONENTS:
        keep = [i for i, c in enumerate(cols) if comp_of[c] != comp]
        o, _ = cross_validated_scores("A", X[:, keep], fold, ctx, cv)
        ranks[f"model_A - {comp}"] = positive_ranks(within_group_percentile(o, fold), y)
        log.info("ablation A without %s done", comp)
    logc = np.log(df[[f"comp_{c}" for c in COMPONENTS]].to_numpy())
    ranks["baseline (full)"] = positive_ranks(within_group_percentile(df.score.to_numpy(), fold), y)
    for j, comp in enumerate(COMPONENTS):
        s = np.exp(np.delete(logc, j, axis=1).mean(1))
        ranks[f"baseline - {comp}"] = positive_ranks(within_group_percentile(s, fold), y)
    raw = df[[f"raw_{c}" for c in COMPONENTS]].to_numpy()
    for eps in cv["stretch"]["epsilon_grid"]:
        s = np.exp(np.log(np.clip(raw, eps, 1.0)).mean(1))
        ranks[f"baseline eps={eps}"] = positive_ranks(within_group_percentile(s, fold), y)
    point = {m: metric_row(r, fracs) for m, r in ranks.items()}
    boot = block_bootstrap(ranks, blocks[y == 1], fracs, cv["evaluation"]["bootstrap_reps"], cv["seed"])
    pairs = [(f"model_A - {c}", "model_A (full)") for c in COMPONENTS]
    pairs += [(f"baseline - {c}", "baseline (full)") for c in COMPONENTS]
    pairs += [(f"baseline eps={e}", "baseline (full)") for e in cv["stretch"]["epsilon_grid"]]
    paired = paired_differences(boot, pairs, point).query("metric in ['auc', 'capture@10']").round(3)
    abl = pd.DataFrame([{"variant": m, **{k: round(v, 3) for k, v in r.items()}} for m, r in point.items()])

    lines = [
        "# Stretch: per-cell uncertainty and component ablations",
        "",
        "## Per-cell uncertainty (Model A)",
        "",
        f"{len(P)} refits: 5 spatial-fold training sets + {cv['stretch']['uncertainty_refits']} bootstrap "
        f"resamples of the {len(ub)} positive 50 km blocks (C = {C}). "
        "Spread is in regional-percentile points. "
        "Distance bands use known deposits for this diagnostic only (never as a feature).",
        "",
        *md_table(unc_band),
        "",
        f"Cells with mean percentile >= 90: {len(top):,}; share of them in the top 10 % in >= 80 % "
        f"of refits: {stable_top:.2f}. Output: data/outputs/uncertainty.parquet "
        "(pct_std, pct_p10_p90_width, top10_share).",
        "",
        "## Component ablations (reported only - not used to pick a design)",
        "",
        *md_table(abl),
        "",
        "Paired differences vs the full variant (same block-bootstrap resamples):",
        "",
        *md_table(paired),
    ]
    (REPORTS_DIR / "ablation_uncertainty.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    log.info("done: uncertainty bands %s", unc_band.to_dict("records"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
