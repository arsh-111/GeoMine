"""Transparent, label-free baseline (CLAUDE.md §7, rule 5).

    feature f in [0,1]  ->  criterion s_k = max(sub-class features)          (S3a,S3b -> S3)
    component c_i = clip(1 - prod_k (1 - s_k), eps, 1)                       (fuzzy algebraic sum)
    S = 100 * prod_i c_i ** (w_i / sum w)                                    (weighted geometric mean)

Exact decompositions (tested):
    ln(S/100)      = sum_i (w_i/sum w) * ln c_i          -> component contributions (log space, all <= 0)
    ln(1 - c_i^*)  = sum_k ln(1 - s_k)                   -> criterion contributions inside a component
                                                            (c_i^* = unclipped component score)
This module takes ONLY the feature table and config: there is no label input anywhere in its API.
"""

from __future__ import annotations

import re
import warnings

import numpy as np
import pandas as pd

from src.features.layer_audit import feature_entries

COMPONENTS = ("source", "energy", "pathway", "deposition")
CRITERION_RE = re.compile(r"^([SDPT]\d+)")


def criterion_of(ga_criterion: str) -> str:
    """'S3a' -> 'S3', 'T1c1' -> 'T1', 'D3' -> 'D3'."""
    m = CRITERION_RE.match(ga_criterion)
    if not m:
        raise ValueError(f"unrecognised GA criterion code {ga_criterion!r}")
    return m.group(1)


def criterion_map(cfg: dict) -> dict[str, dict]:
    """criterion -> {component, columns[]} from configs/features.yaml."""
    out: dict[str, dict] = {}
    for e in feature_entries(cfg):
        k = criterion_of(e["ga_criterion"])
        d = out.setdefault(k, {"component": e["component"], "columns": []})
        if d["component"] != e["component"]:
            raise ValueError(f"criterion {k} spans components {d['component']} and {e['component']}")
        d["columns"].append(e["ga_criterion"])
    return out


def fuzzy_or(values: np.ndarray) -> np.ndarray:
    """Probabilistic OR over axis 1, NaN treated as 0 (no evidence)."""
    v = np.nan_to_num(np.clip(values, 0.0, 1.0), nan=0.0)
    return 1.0 - np.prod(1.0 - v, axis=1)


def compute_baseline(features: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """Score every cell. Returns criterion, component, score, percentile and log-contribution columns."""
    b = cfg["baseline"]
    if b["criterion_aggregation"] != "max" or b["component_aggregation"] != "fuzzy_or":
        raise ValueError("only criterion_aggregation=max and component_aggregation=fuzzy_or are implemented")
    eps = float(b["epsilon"])
    w = np.array([float(b["weights"][c]) for c in COMPONENTS])
    if (w <= 0).any():
        raise ValueError("baseline weights must be positive")
    wn = w / w.sum()

    out = pd.DataFrame({"cell_id": features["cell_id"].to_numpy()})
    crit = criterion_map(cfg)
    for k, d in crit.items():
        vals = features[d["columns"]].to_numpy(dtype="float64")
        with warnings.catch_warnings():  # all-NaN rows (missing layer) -> NaN, silently
            warnings.simplefilter("ignore", RuntimeWarning)
            out[f"crit_{k}"] = np.nanmax(vals, axis=1)
    comps = np.empty((len(out), len(COMPONENTS)))
    for j, comp in enumerate(COMPONENTS):
        ks = [k for k, d in crit.items() if d["component"] == comp]
        raw = fuzzy_or(out[[f"crit_{k}" for k in ks]].to_numpy())
        out[f"raw_{comp}"] = raw
        comps[:, j] = np.clip(raw, eps, 1.0)
        out[f"comp_{comp}"] = comps[:, j]
    logc = np.log(comps) * wn  # per-component log contributions (<= 0)
    for j, comp in enumerate(COMPONENTS):
        out[f"logcontrib_{comp}"] = logc[:, j]
    total = logc.sum(axis=1)
    out["score"] = 100.0 * np.exp(total)
    with np.errstate(invalid="ignore", divide="ignore"):
        for j, comp in enumerate(COMPONENTS):  # share of the total deduction (0 when S == 100)
            out[f"deduction_share_{comp}"] = np.where(total < 0, logc[:, j] / total, 0.0)
    out["percentile"] = 100.0 * out["score"].rank(method="max", pct=True)
    return out
