"""Per-cell coverage / reliability flags and confidence (CLAUDE.md §8; rules in configs/explanations.yaml).

Flags (all vectorised):
  missing   - a zero_is_missing layer (D3, P3) has no data in the cell
  thin      - >= thin_score_share of the cell's points above the floor come from coarse-geophysics layers
  edge      - cell less than edge_footprint_frac inside the GA data footprint
  far       - farther than far_from_validation_km from the nearest known IOCG cell (info only, no level)
  unstable  - Model A refit percentile spread above refit_pct_std
  disagree  - |baseline percentile - Model A percentile| above model_disagreement_pct
  offshore  - cell centre inside the APPROXIMATE Gulf polygon (configs/places.yaml) -> always "low"
Distances to deposits are used here only as reliability context and post-hoc filters, never in a score.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import shapely

from src.features.build_features import feature_column
from src.features.layer_audit import feature_entries

LEVELS = ("high", "medium", "low")
DATA_FLAGS = ("missing", "thin", "edge")
MODEL_FLAGS = ("unstable", "disagree")
INFO_FLAGS = ("far",)  # reported, costs no confidence level


def offshore_mask(lon: np.ndarray, lat: np.ndarray, places: dict) -> np.ndarray:
    polys = [shapely.Polygon(v["polygon"]) for v in places.get("offshore", {}).values()]
    m = np.zeros(len(lon), dtype=bool)
    for p in polys:
        m |= shapely.contains_xy(p, np.asarray(lon), np.asarray(lat))
    return m


def thin_layers(layer_pts: pd.DataFrame, fcfg: dict, categories: list[str], share: float) -> pd.Series:
    """Comma-joined thin layers (with points > 0) where >= ``share`` of the cell's points above the
    no-evidence floor come from layers tagged with ``categories``; "" otherwise."""
    entries = feature_entries(fcfg)
    thin = [feature_column(e) for e in entries if set(e.get("thin", [])) & set(categories)]
    tot = layer_pts.sum(axis=1).to_numpy()
    thin_tot = layer_pts[thin].sum(axis=1).to_numpy()
    with np.errstate(invalid="ignore", divide="ignore"):
        dominated = (tot > 0) & (thin_tot / np.where(tot > 0, tot, 1) >= share)
    out = pd.Series("", index=layer_pts.index, dtype=object)
    if dominated.any():
        used = layer_pts.loc[dominated, thin].gt(0)
        out.loc[dominated] = used.apply(lambda r: ",".join(r.index[r]), axis=1)
    return out


def confidence(flags: pd.DataFrame) -> pd.Series:
    """0 levels lost -> high, 1 -> medium, >=2 -> low; offshore -> low (rule in explanations.yaml)."""
    lost = flags[list(DATA_FLAGS)].sum(axis=1) + flags[list(MODEL_FLAGS)].any(axis=1).astype(int)
    lvl = np.minimum(lost.to_numpy(), 2)
    lvl = np.where(flags["offshore"].to_numpy(), 2, lvl)
    return pd.Series(np.array(LEVELS)[lvl], index=flags.index)


def build_flags(df: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """df needs: missing_layers, thin_layers, footprint_frac, dist_iocg_km, pct_std, percentile,
    pct_A, offshore."""
    c = cfg["coverage"]
    return pd.DataFrame(
        {
            "missing": df["missing_layers"].str.len() > 0,
            "thin": df["thin_layers"].str.len() > 0,
            "edge": df["footprint_frac"] < c["edge_footprint_frac"],
            "far": df["dist_iocg_km"] > c["far_from_validation_km"],
            "unstable": df["pct_std"] > c["refit_pct_std"],
            "disagree": (df["percentile"] - df["pct_A"]).abs() > c["model_disagreement_pct"],
            "offshore": df["offshore"].astype(bool),
        },
        index=df.index,
    )
