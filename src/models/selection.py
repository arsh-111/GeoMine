"""Model-selection protocol (docs/model_selection_protocol.md), applied mechanically.

Primary metric = mean over outer folds of the per-fold ROC-AUC (each fold ranks only its own held-out cells,
positives vs unlabelled background). For the paired block bootstrap everything is written per positive:
u_i = share of unlabelled cells in positive i's fold scoring above it (+ half of ties), so
fold AUC_f = 1 - mean(u_i, i in fold f) and resampling positive blocks is resampling of u_i.
"""

from __future__ import annotations

import numpy as np

from src.models.evaluate import positive_ranks

# Exact layer-level attribution available for the served value (protocol §2.5)
LAYER_LEVEL_ATTRIBUTION = {"baseline": True, "model_A": True, "model_PUBAG": True, "model_B": False}


def per_positive_fold_u(scores: np.ndarray, fold: np.ndarray, y: np.ndarray) -> np.ndarray:
    """u for every positive (order of np.flatnonzero(y == 1)), computed within its own fold."""
    y = np.asarray(y).astype(bool)
    pos = np.flatnonzero(y)
    u = np.full(len(pos), np.nan)
    for f in np.unique(fold):
        m = fold == f
        if y[m].any():
            u[np.isin(pos, np.flatnonzero(m & y))] = positive_ranks(scores[m], y[m])["u"].to_numpy()
    return u


def mean_fold_auc(u: np.ndarray, pos_fold: np.ndarray) -> float:
    return float(np.mean([1.0 - u[pos_fold == f].mean() for f in np.unique(pos_fold)]))


def bootstrap_mean_fold_auc(
    us: dict[str, np.ndarray], pos_fold: np.ndarray, pos_blocks: np.ndarray, reps: int, seed: int
) -> dict[str, np.ndarray]:
    """Draws of mean-fold AUC per method, the SAME positive-block resamples for every method (paired)."""
    rng = np.random.default_rng(seed)
    ub = np.unique(pos_blocks)
    members = [np.flatnonzero(pos_blocks == b) for b in ub]
    out = {m: np.empty(reps) for m in us}
    for r in range(reps):
        idx = np.concatenate([members[i] for i in rng.integers(0, len(ub), len(ub))])
        for m, u in us.items():
            out[m][r] = mean_fold_auc(u[idx], pos_fold[idx])
    return out


def select_model(
    summary: dict[str, dict], draws: dict[str, np.ndarray], scfg: dict, ci: float = 0.95
) -> dict:
    """Apply the protocol. ``summary[m]`` needs mean_fold_auc, capture@10, worst_fold_auc, n_pos,
    n_pos_expected, train_s, peak_rss_mb (resources may be None for label-free/fixed maps)."""
    inc = scfg["incumbent"]
    a = (1 - ci) / 2
    rows, qualified = {}, []
    for c in scfg["candidates"]:
        s, i = summary[c], summary[inc]
        diff = draws[c] - draws[inc]
        lo, hi = float(np.quantile(diff, a)), float(np.quantile(diff, 1 - a))
        delta = s["mean_fold_auc"] - i["mean_fold_auc"]
        checks = {
            "all_positives_evaluated": s["n_pos"] == s["n_pos_expected"],
            "layer_level_attribution": (not scfg["require_layer_level_attribution"])
            or LAYER_LEVEL_ATTRIBUTION.get(c, False),
            "training_time_ok": s.get("train_s") is None or s["train_s"] <= scfg["max_training_s"],
            "memory_ok": s.get("peak_rss_mb") is None or s["peak_rss_mb"] <= scfg["max_peak_rss_mb"],
            "min_improvement": delta >= scfg["min_improvement"],
            "ci_lower_above_zero": (lo > 0) or not scfg["require_ci_lower_above_zero"],
            "capture10_guard": s["capture@10"] - i["capture@10"] >= -scfg["max_capture10_drop"] - 1e-12,
            "worst_fold_guard": s["worst_fold_auc"] >= i["worst_fold_auc"] - scfg["max_worst_fold_drop"],
        }
        ok = all(checks.values())
        rows[c] = {"delta_mean_fold_auc": delta, "ci": [lo, hi], "checks": checks, "qualifies": ok}
        if ok:
            qualified.append(c)
    selected = inc
    if qualified:
        best = max(qualified, key=lambda c: summary[c]["mean_fold_auc"])
        near = [
            c
            for c in qualified
            if summary[best]["mean_fold_auc"] - summary[c]["mean_fold_auc"] <= scfg["tie_break_margin"]
        ]
        selected = min(near, key=scfg["complexity_order"].index)
    return {
        "incumbent": inc,
        "selected": selected,
        "changed": selected != inc,
        "candidates": rows,
        "rule": "docs/model_selection_protocol.md",
    }
