"""Locked 2 km analysis grid in EPSG:3577 (CLAUDE.md §1, §6).

Conventions
* Cell ID ``c_{row}_{col}``; row 0 is the northern-most row, col 0 the western-most column.
* Grid origin = footprint bounds in EPSG:3577 snapped *outward* to multiples of the cell size, so the
  grid is reproducible from config alone.
* A cell is **valid** iff its centre, back-projected to EPSG:4283, lies inside the GA raster footprint
  (an axis-aligned lon/lat rectangle, which is curved in Albers).
All functions are vectorised over NumPy arrays; there are no Python loops over cells.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from functools import cached_property

import numpy as np
import pandas as pd
from pyproj import Transformer

CELL_ID_RE = re.compile(r"^c_(\d+)_(\d+)$")


@dataclass(frozen=True)
class GridSpec:
    crs: str
    source_crs: str
    cell: float
    x_min: float
    y_max: float
    nrows: int
    ncols: int
    lon_min: float
    lon_max: float
    lat_min: float
    lat_max: float

    # --- transforms -------------------------------------------------------------------------
    @cached_property
    def _fwd(self) -> Transformer:
        return Transformer.from_crs(self.source_crs, self.crs, always_xy=True)

    @cached_property
    def _inv(self) -> Transformer:
        return Transformer.from_crs(self.crs, self.source_crs, always_xy=True)

    def lonlat_to_xy(self, lon, lat):
        return self._fwd.transform(np.asarray(lon, dtype="float64"), np.asarray(lat, dtype="float64"))

    def xy_to_lonlat(self, x, y):
        return self._inv.transform(np.asarray(x, dtype="float64"), np.asarray(y, dtype="float64"))

    # --- index arithmetic ---------------------------------------------------------------------
    @property
    def x_max(self) -> float:
        return self.x_min + self.ncols * self.cell

    @property
    def y_min(self) -> float:
        return self.y_max - self.nrows * self.cell

    def rowcol_to_xy(self, row, col):
        """Cell-centre coordinates (EPSG:3577)."""
        row, col = np.asarray(row), np.asarray(col)
        return self.x_min + (col + 0.5) * self.cell, self.y_max - (row + 0.5) * self.cell

    def xy_to_rowcol(self, x, y):
        """Row/col containing (x, y); -1 where outside the grid rectangle."""
        col = np.floor((np.asarray(x) - self.x_min) / self.cell).astype("int64")
        row = np.floor((self.y_max - np.asarray(y)) / self.cell).astype("int64")
        inside = (row >= 0) & (row < self.nrows) & (col >= 0) & (col < self.ncols)
        return np.where(inside, row, -1), np.where(inside, col, -1)

    def in_footprint(self, lon, lat):
        lon, lat = np.asarray(lon), np.asarray(lat)
        return (lon >= self.lon_min) & (lon <= self.lon_max) & (lat >= self.lat_min) & (lat <= self.lat_max)

    def is_valid(self, row, col):
        """Valid-cell mask: rowcol inside the grid AND cell centre inside the footprint."""
        row, col = np.asarray(row), np.asarray(col)
        inside = (row >= 0) & (row < self.nrows) & (col >= 0) & (col < self.ncols)
        x, y = self.rowcol_to_xy(np.where(inside, row, 0), np.where(inside, col, 0))
        lon, lat = self.xy_to_lonlat(x, y)
        return inside & self.in_footprint(lon, lat)

    # --- public cell API ------------------------------------------------------------------------
    @staticmethod
    def cell_id(row, col) -> str:
        return f"c_{int(row)}_{int(col)}"

    @staticmethod
    def parse_cell_id(cell_id: str) -> tuple[int, int]:
        m = CELL_ID_RE.match(cell_id)
        if not m:
            raise ValueError(f"malformed cell id: {cell_id!r}")
        return int(m.group(1)), int(m.group(2))

    def lonlat_to_cell(self, lon: float, lat: float) -> str | None:
        """ID of the valid cell containing (lon, lat) in EPSG:4283, or None if there is none."""
        if not (np.isfinite(lon) and np.isfinite(lat)):
            return None
        x, y = self.lonlat_to_xy(lon, lat)
        row, col = self.xy_to_rowcol(x, y)
        if row < 0 or not bool(self.is_valid(row, col)):
            return None
        return self.cell_id(row, col)

    def cell_to_lonlat(self, cell_id: str) -> tuple[float, float]:
        """Cell-centre (lon, lat) in EPSG:4283. Raises ValueError for malformed/invalid cells."""
        row, col = self.parse_cell_id(cell_id)
        if not bool(self.is_valid(row, col)):
            raise ValueError(f"cell {cell_id} is outside the valid-cell mask")
        lon, lat = self.xy_to_lonlat(*self.rowcol_to_xy(row, col))
        return float(lon), float(lat)

    def cell_bounds(self, cell_id: str) -> tuple[float, float, float, float]:
        """(x_min, y_min, x_max, y_max) of a cell in EPSG:3577."""
        row, col = self.parse_cell_id(cell_id)
        x0 = self.x_min + col * self.cell
        y1 = self.y_max - row * self.cell
        return x0, y1 - self.cell, x0 + self.cell, y1

    def metadata(self) -> dict:
        d = asdict(self)
        d.update(
            x_max=self.x_max,
            y_min=self.y_min,
            cell_id_format="c_{row}_{col}",
            row_order="north_to_south",
            col_order="west_to_east",
            valid_rule="cell centre (EPSG:4283) inside GA raster footprint",
        )
        return d


def footprint_xy(cfg: dict) -> tuple[np.ndarray, np.ndarray]:
    """Footprint ring (closed, counter-clockwise from SW) in the metric CRS, edges densified."""
    fp, n = cfg["footprint"], int(cfg["footprint_densify_points"])
    lons = np.linspace(fp["lon_min"], fp["lon_max"], n)
    lats = np.linspace(fp["lat_min"], fp["lat_max"], n)
    edge_lon = np.concatenate([lons, np.full(n, fp["lon_max"]), lons[::-1], np.full(n, fp["lon_min"])])
    edge_lat = np.concatenate([np.full(n, fp["lat_min"]), lats, np.full(n, fp["lat_max"]), lats[::-1]])
    return Transformer.from_crs(cfg["source_crs"], cfg["crs"], always_xy=True).transform(edge_lon, edge_lat)


def build_grid_spec(cfg: dict) -> GridSpec:
    """Build the grid from configs/grid.yaml (footprint projected with densified edges)."""
    fp, cell = cfg["footprint"], float(cfg["cell_size_m"])
    x, y = footprint_xy(cfg)
    x_min = np.floor(x.min() / cell) * cell
    x_max = np.ceil(x.max() / cell) * cell
    y_min = np.floor(y.min() / cell) * cell
    y_max = np.ceil(y.max() / cell) * cell
    return GridSpec(
        crs=cfg["crs"],
        source_crs=cfg["source_crs"],
        cell=cell,
        x_min=float(x_min),
        y_max=float(y_max),
        nrows=int(round((y_max - y_min) / cell)),
        ncols=int(round((x_max - x_min) / cell)),
        lon_min=fp["lon_min"],
        lon_max=fp["lon_max"],
        lat_min=fp["lat_min"],
        lat_max=fp["lat_max"],
    )


def build_grid_table(spec: GridSpec) -> pd.DataFrame:
    """One row per VALID cell: cell_id, row, col, x, y (EPSG:3577 centre), lon, lat (EPSG:4283 centre)."""
    rows, cols = np.meshgrid(np.arange(spec.nrows), np.arange(spec.ncols), indexing="ij")
    rows, cols = rows.ravel(), cols.ravel()
    x, y = spec.rowcol_to_xy(rows, cols)
    lon, lat = spec.xy_to_lonlat(x, y)
    keep = spec.in_footprint(lon, lat)
    rows, cols = rows[keep], cols[keep]
    ids = np.char.add(np.char.add(np.char.add("c_", rows.astype(str)), "_"), cols.astype(str))
    return pd.DataFrame(
        {
            "cell_id": ids,
            "row": rows.astype("int32"),
            "col": cols.astype("int32"),
            "x": x[keep],
            "y": y[keep],
            "lon": lon[keep],
            "lat": lat[keep],
        }
    )
