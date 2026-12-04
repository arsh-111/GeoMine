"""Exact attributions of the label-free baseline score (CLAUDE.md §8). Vectorised over cells.

Two exact identities (both tested):

1. Deductions by component:  S = 100 - sum_c D_c
   D_c = (100 - S) * logc_c / sum(logc),  logc_c = w_c ln(c_c) <= 0  (0 when S == 100)

2. Gains by layer:           S = S_floor + sum_layers L_l
   S_floor = 100 * prod eps^w_c = 100 * eps  (every component at the epsilon floor: no evidence at all)
   G_c = w_c (ln c_c - ln eps) >= 0, so  ln(S / S_floor) = sum_c G_c;  P_c = (S - S_floor) * G_c / sum G
   Inside a component the fuzzy OR is additive in log space: -ln(1 - raw_c) = sum_k -ln(1 - crit_k), so
   criterion k gets share e_k / sum e, with e_k = -ln(1 - crit_k). A criterion is the max of its
   sub-class layers, so its share goes to the arg-max layer. If a criterion equals 1 (e_k infinite) the
   saturated criteria of that component share it equally (documented convention).

Points are in score points (0-100). Layer points explain the score *above the no-evidence floor*;
component deductions explain the gap *below 100*. Neither is a geological causation claim.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from src.features.build_features import feature_column
from src.features.layer_audit import feature_entries
from src.models.baseline import COMPONENTS, criterion_map


def _weights(cfg: dict) -> np.ndarray:
    w = np.array([float(cfg["baseline"]["weights"][c]) for c in COMPONENTS])
    return w / w.sum()


def component_deductions(base: pd.DataFrame) -> pd.DataFrame:
    """D_c (points) per component; rows sum to 100 - score."""
    logc = base[[f"logcontrib_{c}" for c in COMPONENTS]].to_numpy()
    total = logc.sum(axis=1, keepdims=True)
    gap = (100.0 - base["score"].to_numpy())[:, None]
    with np.errstate(invalid="ignore", divide="ignore"):
        d = np.where(total < 0, gap * logc / total, 0.0)
    return pd.DataFrame(d, columns=[f"ded_{c}" for c in COMPONENTS], index=base.index)


def floor_score(cfg: dict) -> float:
    eps = float(cfg["baseline"]["epsilon"])
    return float(100.0 * np.prod(eps ** _weights(cfg)))


def component_gains(base: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """P_c (points above the floor) per component; rows sum to score - S_floor."""
    eps = float(cfg["baseline"]["epsilon"])
    comps = base[[f"comp_{c}" for c in COMPONENTS]].to_numpy()
    g = _weights(cfg) * (np.log(comps) - np.log(eps))
    tot = g.sum(axis=1, keepdims=True)
    above = (base["score"].to_numpy() - floor_score(cfg))[:, None]
    with np.errstate(invalid="ignore", divide="ignore"):
        p = np.where(tot > 0, above * g / tot, 0.0)
    return pd.DataFrame(p, columns=[f"gain_{c}" for c in COMPONENTS], index=base.index)


def layer_points(features: pd.DataFrame, base: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """L_l (points) per feature layer; rows sum to score - S_floor (exactly, up to float error)."""
    gains = component_gains(base, cfg)
    crit = criterion_map(cfg)
    n = len(features)
    out = {feature_column(e): np.zeros(n) for e in feature_entries(cfg)}
    for comp in COMPONENTS:
        ks = [k for k, d in crit.items() if d["component"] == comp]
        vals = np.column_stack([np.nan_to_num(base[f"crit_{k}"].to_numpy(), nan=0.0) for k in ks])
        sat = vals >= 1.0
        with np.errstate(divide="ignore"):
            e = -np.log1p(-np.where(sat, 0.0, vals))
        any_sat = sat.any(axis=1, keepdims=True)
        e_sum = e.sum(axis=1, keepdims=True)
        with np.errstate(invalid="ignore", divide="ignore"):
            share = np.where(
                any_sat,
                sat / np.maximum(sat.sum(axis=1, keepdims=True), 1),
                np.where(e_sum > 0, e / e_sum, 0.0),
            )
        pts = share * gains[f"gain_{comp}"].to_numpy()[:, None]
        for j, k in enumerate(ks):
            cols = crit[k]["columns"]
            sub = features[cols].to_numpy(dtype="float64")
            sub = np.where(np.isnan(sub), -np.inf, sub)
            arg = np.argmax(sub, axis=1)  # the sub-class layer that sets the max
            for i, c in enumerate(cols):
                out[c] = out[c] + np.where(arg == i, pts[:, j], 0.0)
    return pd.DataFrame(out, index=features.index)
