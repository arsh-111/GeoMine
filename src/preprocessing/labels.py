"""Positive labels from Appendix A + configs/deposit_classes.yaml (CLAUDE.md §6 Labels, rules 2, 7, 9).

Deposits only ever become: positive cells, evaluation targets and post-hoc target filters. Nothing here
produces a feature. Everything that is not a positive cell is *unlabelled*, never a negative.

Reproducibility: inputs are the Appendix A workbook and the committed YAML only (no Appendix C read).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from src.preprocessing.grid import GridSpec

log = logging.getLogger(__name__)


@dataclass
class LabelResult:
    deposits: pd.DataFrame  # one row per candidate deposit (strict or sensitivity) with step flags
    strict_cells: pd.DataFrame  # one row per positive cell (strict)
    sensitivity_cells: pd.DataFrame  # one row per positive cell (strict + sensitivity deposits)
    counts: pd.DataFrame  # step-by-step counts
    dropped: pd.DataFrame  # every class-relevant deposit dropped at a step, with the step name
    # ALL deposits (any commodity/class) surviving step 5: used only for post-hoc target filtering
    # (/targets min_km_from_known, decision 2026-12-04) - never for labels, features or metrics.
    known_deposits: pd.DataFrame | None = None


def read_appendix_a(path: Path, cols: dict) -> pd.DataFrame:
    """Read the deposits sheet; add ``source_row`` (1-based Excel row) as the stable record key."""
    df = pd.read_excel(path, sheet_name=cols["sheet"], engine="openpyxl")
    missing = [c for k, c in cols.items() if k != "sheet" and c not in df.columns]
    if missing:
        raise KeyError(f"Appendix A is missing expected columns {missing}")
    df = df.copy()  # de-fragment the 300-column frame before inserting
    df.insert(0, "source_row", df.index + 2)  # header is Excel row 1
    return df


def _eno_str(v) -> str:
    s = str(v).strip()
    return s[:-2] if s.endswith(".0") else s


def strict_mask(df: pd.DataFrame, cfg: dict) -> pd.Series:
    """Rows whose principal group is an included class; verifies principal types against the config."""
    c = cfg["columns"]
    groups = [g["value"] for g in cfg["strict"]["include_principal_groups"]]
    m = df[c["principal_group"]].isin(groups)
    allowed = {t["value"] for t in cfg["strict"]["expected_principal_types"]}
    bad = df.loc[m & ~df[c["principal_type"]].isin(allowed), [c["name"], c["principal_type"]]]
    if len(bad):
        raise ValueError(
            "strict rows with unexpected principal type (update config deliberately): "
            f"{bad.to_dict('records')}"
        )
    return m


def sensitivity_mask(df: pd.DataFrame, cfg: dict) -> pd.Series:
    """Rows named in the sensitivity block; each must match exactly one row by name AND ENO."""
    c = cfg["columns"]
    m = pd.Series(False, index=df.index)
    for d in cfg["sensitivity"]["deposits"]:
        hit = df[c["name"]].eq(d["name"]) & df[c["id"]].map(_eno_str).eq(str(d["eno"]))
        if int(hit.sum()) != 1:
            raise ValueError(
                f"sensitivity deposit {d['name']} (ENO {d['eno']}) matched {int(hit.sum())} rows"
            )
        m |= hit
    return m


def snap_to_cells(lon: np.ndarray, lat: np.ndarray, grid: GridSpec) -> np.ndarray:
    """Vectorised lon/lat -> cell_id (None where no valid cell)."""
    x, y = grid.lonlat_to_xy(lon, lat)
    row, col = grid.xy_to_rowcol(x, y)
    ok = (row >= 0) & grid.is_valid(row, col)
    return np.array([f"c_{r}_{q}" if k else None for r, q, k in zip(row, col, ok, strict=True)], dtype=object)


def _cells(dep: pd.DataFrame, name_col: str) -> pd.DataFrame:
    g = dep.dropna(subset=["cell_id"]).sort_values("source_row").groupby("cell_id", sort=True)
    out = g.agg(
        n_deposits=("source_row", "size"),
        deposits=(name_col, "; ".join),
        source_rows=("source_row", lambda s: ";".join(map(str, s))),
    ).reset_index()
    rc = out["cell_id"].str.extract(r"^c_(\d+)_(\d+)$").astype("int32")
    out.insert(1, "row", rc[0])
    out.insert(2, "col", rc[1])
    return out


def build_labels(appendix_a: Path, cfg: dict, grid: GridSpec, study_area: dict) -> LabelResult:
    """Run every filter step, recording counts after each (CLAUDE.md §6 step 6)."""
    c = cfg["columns"]
    df = read_appendix_a(appendix_a, c)
    is_strict = strict_mask(df, cfg)
    is_sens = sensitivity_mask(df, cfg) & ~is_strict
    relevant = is_strict | is_sens

    has_xy = df[c["lon"]].notna() & df[c["lat"]].notna()
    in_bbox = (
        has_xy
        & df[c["lon"]].between(study_area["lon_min"], study_area["lon_max"])
        & df[c["lat"]].between(study_area["lat_min"], study_area["lat_max"])
    )
    in_fp = has_xy & pd.Series(
        grid.in_footprint(df[c["lon"]].fillna(0), df[c["lat"]].fillna(0)), index=df.index
    )
    cell = pd.Series(None, index=df.index, dtype=object)
    cell[in_fp] = snap_to_cells(df.loc[in_fp, c["lon"]].to_numpy(), df.loc[in_fp, c["lat"]].to_numpy(), grid)
    snapped = cell.notna()

    steps = [
        ("1. Appendix A rows", pd.Series(True, index=df.index)),
        ("2. with coordinates", has_xy),
        ("3. inside brief study-area bbox (130.25-142.12E, 13.11-22.55S)", in_bbox),
        ("4. inside GA raster footprint (grid extent)", in_bbox & in_fp),
        ("5. snapped to a valid 2 km cell", in_bbox & in_fp & snapped),
    ]
    rows, dropped = [], []
    prev = None
    for name, m in steps:
        rows.append(
            {
                "step": name,
                "all_deposits": int(m.sum()),
                "strict_iocg": int((m & is_strict).sum()),
                "sensitivity_only": int((m & is_sens).sum()),
            }
        )
        if prev is not None:
            for i in df.index[prev & ~m & relevant]:
                dropped.append(
                    {
                        "step": name,
                        "deposit": df.at[i, c["name"]],
                        "source_row": int(df.at[i, "source_row"]),
                        "set": "strict" if is_strict[i] else "sensitivity_only",
                        "lon": df.at[i, c["lon"]],
                        "lat": df.at[i, c["lat"]],
                    }
                )
        prev = m
    final = in_bbox & in_fp & snapped

    keep_cols = [
        "source_row",
        c["name"],
        c["id"],
        c["principal_group"],
        c["principal_type"],
        c["lon"],
        c["lat"],
    ]
    dep = df.loc[relevant, keep_cols].copy()
    dep["set"] = np.where(is_strict[relevant], "strict", "sensitivity_only")
    dep["in_study_bbox"] = in_bbox[relevant]
    dep["in_footprint"] = in_fp[relevant]
    dep["cell_id"] = cell[relevant].where(final[relevant])
    dep[c["id"]] = dep[c["id"]].map(lambda v: _eno_str(v) if pd.notna(v) and str(v).strip() else None)

    strict_cells = _cells(dep[dep["set"].eq("strict")], c["name"])
    sens_cells = _cells(dep, c["name"])
    rows.append(
        {
            "step": "6. unique positive cells (de-duplicated per cell)",
            "all_deposits": None,
            "strict_iocg": len(strict_cells),
            "sensitivity_only": len(sens_cells) - len(strict_cells),
        }
    )
    counts = pd.DataFrame(rows).astype({"all_deposits": "Int64"})
    for r in counts.itertuples():
        log.info(
            "%-62s all=%s strict=%s sensitivity_only=%s",
            r.step,
            r.all_deposits,
            r.strict_iocg,
            r.sensitivity_only,
        )
    for d in dropped:
        log.warning(
            "dropped %s deposit %r at step %r (lon=%s, lat=%s)",
            d["set"],
            d["deposit"],
            d["step"],
            d["lon"],
            d["lat"],
        )
    known = df.loc[final, keep_cols].copy()
    known["cell_id"] = cell[final]
    known["strict_iocg"] = is_strict[final]
    known[c["id"]] = known[c["id"]].map(lambda v: _eno_str(v) if pd.notna(v) and str(v).strip() else None)
    known = known.rename(
        columns={
            c["name"]: "deposit",
            c["id"]: "eno",
            c["principal_group"]: "principal_group",
            c["principal_type"]: "principal_type",
            c["lon"]: "lon",
            c["lat"]: "lat",
        }
    ).reset_index(drop=True)
    return LabelResult(
        dep.reset_index(drop=True), strict_cells, sens_cells, counts, pd.DataFrame(dropped), known
    )
