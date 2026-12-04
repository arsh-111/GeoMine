"""Grid / CRS tests (CLAUDE.md §12): round-trips, 2 km cell area, IDs, bounds, valid mask."""

from __future__ import annotations

import numpy as np
import pytest
from pyproj import Geod

from src.preprocessing.grid import build_grid_spec, build_grid_table
from src.utils.config import REPO_ROOT, load_yaml

HALF_DIAG = 1000 * np.sqrt(2)  # max distance from any point in a 2 km cell to its centre


@pytest.fixture(scope="module")
def spec():
    return build_grid_spec(load_yaml("grid"))


@pytest.fixture(scope="module")
def table(spec):
    return build_grid_table(spec)


def test_locked_grid_parameters(spec):
    assert spec.crs == "EPSG:3577" and spec.source_crs == "EPSG:4283" and spec.cell == 2000
    assert spec.x_min % 2000 == 0 and spec.y_max % 2000 == 0  # origin snapped to cell multiples


def test_footprint_inside_brief_study_area(spec):
    sa = load_yaml("data_sources")["study_area"]
    assert sa["lon_min"] <= spec.lon_min < spec.lon_max <= sa["lon_max"]
    assert sa["lat_min"] <= spec.lat_min < spec.lat_max <= sa["lat_max"]


def test_cell_is_2km_square_4km2(spec):
    x0, y0, x1, y1 = spec.cell_bounds("c_10_20")
    assert x1 - x0 == 2000 and y1 - y0 == 2000 and (x1 - x0) * (y1 - y0) == 4_000_000


def test_cell_bounds_contain_centre_and_tile_without_gaps(spec):
    a = spec.cell_bounds("c_5_5")
    right = spec.cell_bounds("c_5_6")
    below = spec.cell_bounds("c_6_5")
    assert a[2] == right[0] and a[1] == below[3]  # shared edges, no gap/overlap
    cx, cy = spec.rowcol_to_xy(5, 5)
    assert a[0] < cx < a[2] and a[1] < cy < a[3]


def test_row0_is_north_col0_is_west(spec):
    _, y_r0 = spec.rowcol_to_xy(0, 0)
    _, y_r1 = spec.rowcol_to_xy(1, 0)
    x_c0, _ = spec.rowcol_to_xy(0, 0)
    x_c1, _ = spec.rowcol_to_xy(0, 1)
    assert y_r0 > y_r1 and x_c1 > x_c0


def test_cell_id_format_and_parse(spec):
    assert spec.cell_id(12, 345) == "c_12_345"
    assert spec.parse_cell_id("c_12_345") == (12, 345)
    for bad in ["c_1", "x_1_2", "c_-1_2", "c_1_2_3", ""]:
        with pytest.raises(ValueError):
            spec.parse_cell_id(bad)


def test_crs_round_trip_4283_3577(spec):
    rng = np.random.default_rng(0)
    lon = rng.uniform(spec.lon_min, spec.lon_max, 1000)
    lat = rng.uniform(spec.lat_min, spec.lat_max, 1000)
    x, y = spec.lonlat_to_xy(lon, lat)
    lon2, lat2 = spec.xy_to_lonlat(x, y)
    assert np.max(np.abs(lon2 - lon)) < 1e-9 and np.max(np.abs(lat2 - lat)) < 1e-9


def test_point_to_cell_to_centre_round_trip(spec):
    rng = np.random.default_rng(1)
    lon = rng.uniform(spec.lon_min, spec.lon_max, 500)
    lat = rng.uniform(spec.lat_min, spec.lat_max, 500)
    n_checked = 0
    for lo, la in zip(lon, lat, strict=True):
        cid = spec.lonlat_to_cell(lo, la)
        if cid is None:  # only possible in edge cells whose centre is outside the footprint
            continue
        clon, clat = spec.cell_to_lonlat(cid)
        px, py = spec.lonlat_to_xy(lo, la)
        cx, cy = spec.lonlat_to_xy(clon, clat)
        assert np.hypot(px - cx, py - cy) <= HALF_DIAG + 1e-6
        assert spec.lonlat_to_cell(clon, clat) == cid  # centre maps back to the same cell
        n_checked += 1
    assert n_checked > 490


def _ground_area_and_ew_scale(spec, row, col):
    geod = Geod(ellps="GRS80")
    x0, y0, x1, y1 = spec.cell_bounds(spec.cell_id(row, col))
    t = np.linspace(0, 1, 50)
    xs = np.concatenate([x0 + (x1 - x0) * t, np.full(50, x1), x1 - (x1 - x0) * t, np.full(50, x0)])
    ys = np.concatenate([np.full(50, y0), y0 + (y1 - y0) * t, np.full(50, y1), y1 - (y1 - y0) * t])
    lon, lat = spec.xy_to_lonlat(xs, ys)
    area, _ = geod.polygon_area_perimeter(lon, lat)
    lo, la = spec.xy_to_lonlat([x0, x1], [(y0 + y1) / 2] * 2)
    _, _, ew = geod.inv(lo[0], la[0], lo[1], la[1])
    return abs(area), ew


def test_albers_cells_are_4km2_on_the_ground(spec):
    """EPSG:3577 is equal-area: every cell covers 4 km^2 on the ellipsoid, wherever it is in the grid.
    Shape is not preserved: E-W scale differs from 1 by up to ~1-2 % at the grid's northern edge."""
    for row, col in [(0, spec.ncols // 2), (spec.nrows // 2, spec.ncols // 2), (spec.nrows - 1, 5)]:
        area, ew = _ground_area_and_ew_scale(spec, row, col)
        assert area == pytest.approx(4_000_000, rel=1e-4)
        assert abs(ew - 2000) / 2000 < 0.02


def test_outside_and_invalid_inputs(spec):
    assert spec.lonlat_to_cell(120.0, -20.0) is None  # west of footprint
    assert spec.lonlat_to_cell(136.0, -25.0) is None  # south of footprint
    assert spec.lonlat_to_cell(float("nan"), -20.0) is None
    with pytest.raises(ValueError):
        spec.cell_to_lonlat("c_0_0")  # NW grid corner: centre outside footprint
    with pytest.raises(ValueError):
        spec.cell_to_lonlat(f"c_{spec.nrows}_0")  # beyond the grid


def test_locked_places_map_to_valid_cells(spec):
    for name, p in load_yaml("places")["places"].items():
        assert spec.lonlat_to_cell(p["lon"], p["lat"]) is not None, name


def test_grid_table_consistent_with_mask(spec, table):
    assert table["cell_id"].is_unique
    assert len(table) < spec.nrows * spec.ncols  # curved footprint drops corner cells
    assert spec.in_footprint(table["lon"], table["lat"]).all()
    assert spec.is_valid(table["row"], table["col"]).all()
    sample = table.sample(200, random_state=0)
    for r in sample.itertuples():
        assert spec.lonlat_to_cell(r.lon, r.lat) == r.cell_id


@pytest.mark.skipif(not (REPO_ROOT / "data/raw/130587_00_1").exists(), reason="raw data not downloaded")
def test_footprint_matches_real_raster():
    from osgeo import gdal

    gdal.UseExceptions()
    fp = load_yaml("grid")["footprint"]
    gdb = REPO_ROOT / "data/raw/130587_00_1/TISA_IOCG_Prospectivity/IOCG_Input_Data.gdb"
    ds = gdal.Open(f'OpenFileGDB:"{gdb}":D3_norm_int')
    gt = ds.GetGeoTransform()
    assert gt[0] == pytest.approx(fp["lon_min"], abs=1e-6)
    assert gt[3] == pytest.approx(fp["lat_max"], abs=1e-6)
    assert gt[0] + gt[1] * ds.RasterXSize == pytest.approx(fp["lon_max"], abs=1e-6)
    assert gt[3] + gt[5] * ds.RasterYSize == pytest.approx(fp["lat_min"], abs=1e-6)
