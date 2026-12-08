"""Exploratory baseline sensitivity (protocol §5: can never change the served score).

Formulations (notebook Stage 5) and S4/T1a duplicate-evidence variants, all on the SAME 5 outer spatial folds,
positives and metric code as scripts/train_evaluate.py. Fixed maps need no training, so "out-of-fold" here
means each fold's held-out cells are ranked within that fold.

Variants
  served            existing baseline: max within criterion -> fuzzy OR -> eps-clipped weighted geometric mean
  arithmetic        100 * mean_i c_i                                (c_i = unclipped fuzzy-OR components)
  soft_geometric    100 * (prod_i (c_i + 0.01))^(1/4) - 1           (notebook; eps = 0.01, no clipping)
  notebook_geometric  notebook Stage 5 exactly: c_i = mean of the component's layers, S = 100 * prod c_i^(1/4)
  S4T1a_A           = served (S4 in source, T1a in deposition T1)
  S4T1a_B           T1a removed from deposition (S4 kept)
  S4T1a_C           both kept at half credit: S4 and T1a values x 0.5 before aggregation
Outputs: reports/baseline_sensitivity.{md,csv}, reports/figures/baseline_sensitivity_curves.png
"""

from __future__ import annotations

import copy
import logging
import sys
import time
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from train_evaluate import load_tables, per_fold_metrics, pooled_ranks  # noqa: E402

from src.features.layer_audit import feature_entries  # noqa: E402
from src.models.baseline import COMPONENTS, compute_baseline  # noqa: E402
from src.models.evaluate import metric_row, success_curve, within_group_percentile  # noqa: E402
from src.models.selection import bootstrap_mean_fold_auc, mean_fold_auc, per_positive_fold_u  # noqa: E402
from src.models.spatial_cv import assign_folds, block_ids, fold_of_cells  # noqa: E402
from src.utils.config import REPORTS_DIR, load_yaml  # noqa: E402
from src.utils.report import md_table  # noqa: E402

log = logging.getLogger("baseline_sensitivity")
SHARED_ALPHA = 0.5  # Variant C: each of the two interpretations of the shared layer gets half credit


def without_layer(fcfg: dict, criterion: str) -> dict:
    out = copy.deepcopy(fcfg)
    for comp in out["components"].values():
        comp["features"] = [e for e in comp["features"] if e["ga_criterion"] != criterion]
    return out


def variants(feats: pd.DataFrame, fcfg: dict) -> dict[str, tuple[np.ndarray, float]]:
    """name -> (score per cell, seconds to compute)."""
    out = {}

    def timed(name, fn):
        t = time.time()
        s = fn()
        out[name] = (np.asarray(s, dtype=float), time.time() - t)

    served = compute_baseline(feats, fcfg)
    raw = served[[f"raw_{c}" for c in COMPONENTS]].to_numpy()
    timed("served (geometric, eps-clipped)", lambda: compute_baseline(feats, fcfg).score)
    timed("arithmetic mean", lambda: 100 * raw.mean(axis=1))
    timed("soft geometric (eps=0.01)", lambda: 100 * (np.prod(raw + 0.01, axis=1) ** 0.25 - 0.01))

    def notebook():
        comps = []
        for c in COMPONENTS:
            cols = [e["ga_criterion"] for e in fcfg["components"][c]["features"]]
            comps.append(
                feats[cols].to_numpy(dtype=float).mean(axis=1)
            )  # NaN propagates (notebook skipna=False)
        return 100 * np.prod(np.column_stack(comps), axis=1) ** 0.25

    timed("notebook geometric (layer mean, no floor)", notebook)
    timed("S4/T1a variant A (both, full credit) = served", lambda: compute_baseline(feats, fcfg).score)
    timed("S4/T1a variant B (T1a removed)", lambda: compute_baseline(feats, without_layer(fcfg, "T1a")).score)

    def half():
        f = feats.copy()
        f[["S4", "T1a"]] = f[["S4", "T1a"]] * SHARED_ALPHA
        return compute_baseline(f, fcfg).score

    timed("S4/T1a variant C (both, half credit)", half)
    return out


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    cv, fcfg = load_yaml("cv"), load_yaml("features")
    fracs = cv["evaluation"]["area_fractions"]
    df, _ = load_tables()
    feats = df[["cell_id", *[e["ga_criterion"] for e in feature_entries(fcfg)]]]
    y = df.label.to_numpy()
    blocks = block_ids(df.row.to_numpy(), df.col.to_numpy(), cv["blocks"]["size_m"] // 2000)
    fold = fold_of_cells(blocks, assign_folds(blocks, y, cv["folds"]["k"], cv["seed"]))
    pos_fold, pos_blocks = fold[y == 1], blocks[y == 1]

    s4, t1a = df.S4.to_numpy(), df.T1a.to_numpy()
    identical = bool(np.array_equal(s4, t1a, equal_nan=True))
    log.info("S4 == T1a on the 2 km grid: %s", identical)

    vs = variants(feats, fcfg)
    scored = {k: s for k, (s, _) in vs.items()}
    nan_scores = {k: int(np.isnan(s).sum()) for k, s in scored.items()}
    # unscored cells (NaN, notebook formulation with missing D3/P3) rank last - reported, never hidden
    filled = {k: np.nan_to_num(s, nan=-1.0) for k, s in scored.items()}
    us = {k: per_positive_fold_u(s, fold, y) for k, s in filled.items()}
    draws = bootstrap_mean_fold_auc(us, pos_fold, pos_blocks, cv["evaluation"]["bootstrap_reps"], cv["seed"])
    ref = "served (geometric, eps-clipped)"
    rows = []
    for k, s in filled.items():
        f = pd.DataFrame(per_fold_metrics(s, fold, y, fracs))
        diff = draws[k] - draws[ref]
        rows.append(
            {
                "variant": k,
                "mean_fold_auc": round(mean_fold_auc(us[k], pos_fold), 3),
                "delta_vs_served": round(
                    mean_fold_auc(us[k], pos_fold) - mean_fold_auc(us[ref], pos_fold), 3
                ),
                "delta_ci95": f"[{np.quantile(diff, 0.025):+.3f}, {np.quantile(diff, 0.975):+.3f}]",
                "fold_aucs": ", ".join(f"{a:.3f}" for a in f.auc),
                "worst_fold_auc": round(float(f.auc.min()), 3),
                **{m: round(v, 3) for m, v in metric_row(pooled_ranks(s, fold, y), fracs).items()},
                "pct_zero_score": round(100 * float(np.mean(scored[k] == 0)), 2),
                "pct_at_max_tie": round(100 * float(np.mean(scored[k] == np.nanmax(scored[k]))), 2),
                "scored_cells": int(len(s) - nan_scores[k]),
                "runtime_s": round(vs[k][1], 3),
            }
        )
    res = pd.DataFrame(rows)
    res.to_csv(REPORTS_DIR / "baseline_sensitivity.csv", index=False)

    fig, ax = plt.subplots(figsize=(6.5, 5))
    for k, s in filled.items():
        xs, cs = success_curve(within_group_percentile(s, fold), y)
        ax.plot(xs * 100, cs * 100, label=k, lw=1.2)
    ax.plot([0, 100], [0, 100], color="#bbbbbb", lw=0.8)
    ax.set(
        xlabel="% of area (within fold)",
        ylabel="% of positive cells captured",
        xlim=(0, 100),
        ylim=(0, 100),
        title="Baseline sensitivity: success-rate curves (exploratory)",
    )
    ax.legend(fontsize=6, loc="lower right")
    fig.tight_layout()
    (REPORTS_DIR / "figures").mkdir(exist_ok=True)
    fig.savefig(REPORTS_DIR / "figures/baseline_sensitivity_curves.png", dpi=130)
    plt.close(fig)

    lines = [
        "# Baseline sensitivity (EXPLORATORY - cannot change the served score)",
        "",
        f"Same 5 outer spatial folds, {int(y.sum())} positive cells, {len(y):,} cells and metric code as "
        "reports/validation.md. Some of these formulations were already seen in the notebook, so the "
        "results are "
        "exploratory by construction (docs/model_selection_protocol.md §5). Delta CIs: paired block "
        "bootstrap of "
        "mean-fold AUC.",
        "",
        *md_table(res),
        "",
        "## S4 / T1a duplicate evidence",
        "",
        f"* Numerical check on the 2 km grid: S4 and T1a are {'IDENTICAL' if identical else 'NOT identical'} "
        "in every cell (full-resolution pixel identity: reports/layer_audit.md).",
        "* Lineage: both come from the same Solid Geology polygons (Stewart 2019; ASUD) in GA's criteria "
        "table - "
        "S4 'hematite/ironstone/BIF/magnetic sediments' as an Fe source, T1a 'pre- or syn-IOCG iron "
        "oxide-rich "
        "rocks' as a chemical trap. One mapped observation, two geological interpretations.",
        "* Data-driven models: T1a is dropped (exact duplicate, `duplicate_of: S4_norm_int`); S4 is "
        "retained.",
        "* Variant A counts the observation in two components (source via S4, deposition via criterion T1 = "
        "max(T1a, T1b*, T1c*)). Variant B keeps only the source interpretation. Variant C keeps both at half "
        f"credit: S4' = T1a' = {SHARED_ALPHA} x value before aggregation, so a fully covered cell "
        "contributes "
        f"{SHARED_ALPHA} (not 1) to each component's fuzzy OR. Component weights are unchanged and "
        "normalised: "
        "w_i / sum(w) = 1/4, so ln(S/100) = sum_i (1/4) ln c_i; halving reduces the shared layer's pull on "
        "both "
        "c_source and c_deposition.",
        "* Geological consequence: in B, Fe-rich rocks no longer act as a trap, so cells whose deposition "
        "evidence is only T1a fall to the epsilon floor; C is between A and B.",
        "* Decision: the served baseline (Variant A) is retained - exploratory analyses cannot change it.",
        "",
        "![baseline sensitivity](figures/baseline_sensitivity_curves.png)",
    ]
    (REPORTS_DIR / "baseline_sensitivity.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    log.info("\n%s", res.to_string(index=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
