"""Ranking metrics for prospectivity (CLAUDE.md §7): capture rate vs area, success-rate curve, ROC-AUC.

Positives are known deposits; all other cells are UNLABELLED (not negatives), so AUC is biased low/
ambiguous; capture vs area share is the primary metric.

Ties are handled exactly as their expected value under random tie-breaking (important for the baseline,
whose epsilon floor makes many cells tie). Everything is expressed through per-positive quantities so that
the block bootstrap is just resampling of positives:
    lo_i, hi_i = area share strictly above / at-or-above positive i's score
    u_i        = share of unlabelled cells scoring above positive i (+ half of ties)
    capture(x) = mean_i clip((x - lo_i) / (hi_i - lo_i), 0, 1)       AUC = 1 - mean_i u_i
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def positive_ranks(scores: np.ndarray, y: np.ndarray) -> pd.DataFrame:
    """Per-positive (lo, hi, u) in O(n log n). NaN scores are invalid input."""
    s = np.asarray(scores, dtype=float)
    y = np.asarray(y).astype(bool)
    if np.isnan(s).any():
        raise ValueError("scores contain NaN")
    n, n_unl = len(s), int((~y).sum())
    srt = np.sort(s)
    srt_unl = np.sort(s[~y])
    sp = s[y]
    above = n - np.searchsorted(srt, sp, side="right")
    at_or_above = n - np.searchsorted(srt, sp, side="left")
    unl_above = n_unl - np.searchsorted(srt_unl, sp, side="right")
    unl_ties = np.searchsorted(srt_unl, sp, side="right") - np.searchsorted(srt_unl, sp, side="left")
    return pd.DataFrame({"lo": above / n, "hi": at_or_above / n, "u": (unl_above + 0.5 * unl_ties) / n_unl})


def capture_from_ranks(r: pd.DataFrame | dict, x: float) -> float:
    lo, hi = np.asarray(r["lo"]), np.asarray(r["hi"])
    width = np.maximum(hi - lo, 1e-15)
    return float(np.mean(np.clip((x - lo) / width, 0.0, 1.0)))


def auc_from_ranks(r: pd.DataFrame | dict) -> float:
    return float(1.0 - np.mean(np.asarray(r["u"])))


def capture_at(scores, y, x: float) -> float:
    return capture_from_ranks(positive_ranks(scores, y), x)


def auc(scores, y) -> float:
    return auc_from_ranks(positive_ranks(scores, y))


def success_curve(scores, y, n_points: int = 201) -> tuple[np.ndarray, np.ndarray]:
    """(area share, capture share) on a regular area grid from 0 to 1 (tie-aware)."""
    r = positive_ranks(scores, y)
    xs = np.linspace(0, 1, n_points)
    return xs, np.array([capture_from_ranks(r, x) for x in xs])


def within_group_percentile(scores: np.ndarray, groups: np.ndarray) -> np.ndarray:
    """Percentile (0..1, average rank) of each score within its group - pools OOF scores from different
    fold models onto a common scale."""
    s = pd.Series(np.asarray(scores, dtype=float))
    return s.groupby(np.asarray(groups)).rank(method="average", pct=True).to_numpy()


def metric_row(r: pd.DataFrame, area_fracs) -> dict:
    out = {"auc": auc_from_ranks(r), "n_pos": len(r)}
    for x in area_fracs:
        out[f"capture@{int(round(x * 100))}"] = capture_from_ranks(r, x)
    return out


def block_bootstrap(
    ranks: dict[str, pd.DataFrame], pos_blocks: np.ndarray, area_fracs, reps: int, seed: int, ci: float = 0.95
) -> pd.DataFrame:
    """Bootstrap CIs by resampling positive BLOCKS with replacement (same resample for every method, so
    paired differences are valid). ``ranks[m]`` rows must align with ``pos_blocks``."""
    rng = np.random.default_rng(seed)
    ub = np.unique(pos_blocks)
    members = [np.flatnonzero(pos_blocks == b) for b in ub]
    draws: dict[str, list[dict]] = {m: [] for m in ranks}
    for _ in range(reps):
        idx = np.concatenate([members[i] for i in rng.integers(0, len(ub), len(ub))])
        for m, r in ranks.items():
            draws[m].append(metric_row(r.iloc[idx], area_fracs))
    a = (1 - ci) / 2
    rows = []
    for m, d in draws.items():
        df = pd.DataFrame(d).drop(columns="n_pos")
        for col in df.columns:
            rows.append(
                {"method": m, "metric": col, "lo": df[col].quantile(a), "hi": df[col].quantile(1 - a)}
            )
    out = pd.DataFrame(rows)
    out.attrs["draws"] = {m: pd.DataFrame(d) for m, d in draws.items()}
    return out


def paired_differences(
    boot: pd.DataFrame, pairs: list[tuple[str, str]], point: dict[str, dict], ci: float = 0.95
) -> pd.DataFrame:
    """CI of metric(a) - metric(b) using the SAME bootstrap resamples."""
    draws = boot.attrs["draws"]
    a_ = (1 - ci) / 2
    rows = []
    for a, b in pairs:
        diff = draws[a].drop(columns="n_pos") - draws[b].drop(columns="n_pos")
        for col in diff.columns:
            rows.append(
                {
                    "comparison": f"{a} - {b}",
                    "metric": col,
                    "estimate": point[a][col] - point[b][col],
                    "lo": diff[col].quantile(a_),
                    "hi": diff[col].quantile(1 - a_),
                    "p_diff_le_0": float((diff[col] <= 0).mean()),
                }
            )
    return pd.DataFrame(rows)
