"""Per-cell feature table on the locked 2 km grid (CLAUDE.md §6-7).

Each feature layer listed in configs/features.yaml is warped from its native ~90 m EPSG:4283 raster onto
the exact 2 km EPSG:3577 grid with GDAL ``average`` resampling, then divided by the GA scale (1000):
* binary {0,1000} layers -> fraction of the cell covered by the mapped unit/structure (0..1)
* ordinal / continuous layers -> cell mean (0..1)
* ``missing: zero_is_missing`` layers -> zeros are source NoData (excluded from the average); a cell with
  no non-zero source pixel is NaN (missing, flagged later as a missing layer).
Loops run over layers (31), never over cells.
"""

from __future__ import annotations

import logging

import numpy as np
import pandas as pd
import shapely
from osgeo import gdal

from src.features.layer_audit import feature_entries
from src.preprocessing.grid import GridSpec

gdal.UseExceptions()
gdal.SetConfigOption("GDAL_PAM_ENABLED", "NO")  # never write sidecars next to raw data
log = logging.getLogger(__name__)

ID_COLS = ["cell_id", "row", "col"]


def warp_to_grid(
    src: str, spec: GridSpec, src_nodata: float | None = None, src_srs: str = "EPSG:4283"
) -> np.ndarray:
    """Average-resample a raster onto the grid. Returns (nrows, ncols) float64, NaN where no source data."""
    ds = gdal.Warp(
        "",
        src,
        format="MEM",
        srcSRS=src_srs,
        dstSRS=spec.crs,
        outputBounds=(spec.x_min, spec.y_min, spec.x_max, spec.y_max),
        width=spec.ncols,
        height=spec.nrows,
        resampleAlg="average",
        srcNodata=src_nodata,
        dstNodata=np.nan,
        outputType=gdal.GDT_Float64,
    )
    arr = ds.GetRasterBand(1).ReadAsArray()
    gt = ds.GetGeoTransform()
    if not (np.isclose(gt[0], spec.x_min) and np.isclose(gt[3], spec.y_max) and np.isclose(gt[1], spec.cell)):
        raise RuntimeError(f"warp output not aligned to grid: {gt}")
    return arr


def footprint_fraction(
    cells: pd.DataFrame, spec: GridSpec, ring_xy: tuple[np.ndarray, np.ndarray]
) -> np.ndarray:
    """Fraction of each cell's 4 km^2 inside the (curved) raster footprint (vectorised shapely)."""
    poly = shapely.Polygon(np.column_stack(ring_xy))
    x0 = spec.x_min + cells["col"].to_numpy() * spec.cell
    y1 = spec.y_max - cells["row"].to_numpy() * spec.cell
    boxes = shapely.box(x0, y1 - spec.cell, x0 + spec.cell, y1)
    return shapely.area(shapely.intersection(boxes, poly)) / spec.cell**2


def feature_column(entry: dict) -> str:
    """Column name = GA criterion code (e.g. 'S3a', 'T1c1')."""
    return entry["ga_criterion"]


def build_feature_table(
    cfg: dict, spec: GridSpec, cells: pd.DataFrame, layer_path
) -> tuple[pd.DataFrame, dict]:
    """Return (feature table, provenance metadata). ``layer_path(container, layer) -> GDAL path``."""
    scale = float(cfg["baseline"]["feature_scale"])
    rows, cols = cells["row"].to_numpy(), cells["col"].to_numpy()
    out = {c: cells[c].to_numpy() for c in ID_COLS}
    meta = {}
    for e in feature_entries(cfg):
        col = feature_column(e)
        nodata = 0 if e.get("missing") == "zero_is_missing" else None
        arr = warp_to_grid(layer_path(cfg["source_container"], e["layer"]), spec, src_nodata=nodata)
        out[col] = arr[rows, cols] / scale
        meta[col] = {
            "layer": e["layer"],
            "container": cfg["source_container"],
            "component": e["component"],
            "kind": e["kind"],
            "resample": "average",
            "src_crs_declared": "EPSG:4283",
            "src_nodata": nodata,
            "scale": scale,
            "duplicate_of": e.get("duplicate_of"),
        }
        log.info(
            "feature %-5s from %-14s nan=%d mean=%.4f",
            col,
            e["layer"],
            int(np.isnan(out[col]).sum()),
            float(np.nanmean(out[col])),
        )
    return pd.DataFrame(out), meta


def validate_feature_table(df: pd.DataFrame, cfg: dict) -> list[str]:
    """Loud data-validation checks; returns a list of problems (empty = OK)."""
    problems = []
    entries = feature_entries(cfg)
    for e in entries:
        c = feature_column(e)
        v = df[c].to_numpy()
        finite = v[np.isfinite(v)]
        if finite.size and (finite.min() < -1e-9 or finite.max() > 1 + 1e-9):
            problems.append(f"{c}: values outside [0,1] ({finite.min()}, {finite.max()})")
        if np.isnan(v).any() and e.get("missing") != "zero_is_missing":
            problems.append(f"{c}: {int(np.isnan(v).sum())} NaN cells but layer has no missing rule")
        if e.get("duplicate_of"):
            dup = feature_column(next(x for x in entries if x["layer"] == e["duplicate_of"]))
            if not np.allclose(v, df[dup].to_numpy(), equal_nan=True):
                problems.append(f"{c}: declared duplicate_of {dup} but values differ")
    if not df["cell_id"].is_unique:
        problems.append("duplicate cell_id")
    return problems


def ml_feature_columns(cfg: dict) -> list[str]:
    """Feature columns for data-driven models: each physical layer once (drops ``duplicate_of`` entries)."""
    drop = cfg.get("ml", {}).get("drop_duplicates", True)
    return [feature_column(e) for e in feature_entries(cfg) if not (drop and e.get("duplicate_of"))]
