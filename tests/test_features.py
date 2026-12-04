"""Feature-table tests: resampling on synthetic rasters with known answers, validation, ML list."""

from __future__ import annotations

import copy

import numpy as np
import pandas as pd
import pytest
import shapely
from osgeo import gdal, osr

from src.features.build_features import (
    feature_column,
    ml_feature_columns,
    validate_feature_table,
    warp_to_grid,
)
from src.features.layer_audit import feature_entries
from src.preprocessing.grid import build_grid_spec
from src.utils.config import REPO_ROOT, load_yaml

RES = 0.000833333333333  # GA source resolution (deg)


@pytest.fixture(scope="module")
def spec():
    return build_grid_spec(load_yaml("grid"))


def make_raster(path, lon0, lat1, arr):
    """GeoTIFF in EPSG:4283 with north-up geotransform at the GA resolution."""
    drv = gdal.GetDriverByName("GTiff")
    ds = drv.Create(str(path), arr.shape[1], arr.shape[0], 1, gdal.GDT_Int32)
    ds.SetGeoTransform((lon0, RES, 0, lat1, 0, -RES))
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(4283)
    ds.SetProjection(srs.ExportToWkt())
    ds.GetRasterBand(1).WriteArray(arr)
    ds.FlushCache()
    return str(path)


def cell_lonlat_polygon(spec, row, col):
    x0 = spec.x_min + col * spec.cell
    y1 = spec.y_max - row * spec.cell
    t = np.linspace(0, 1, 40)
    xs = np.concatenate(
        [x0 + spec.cell * t, np.full(40, x0 + spec.cell), x0 + spec.cell * (1 - t), np.full(40, x0)]
    )
    ys = np.concatenate(
        [np.full(40, y1 - spec.cell), y1 - spec.cell + spec.cell * t, np.full(40, y1), y1 - spec.cell * t]
    )
    lon, lat = spec.xy_to_lonlat(xs, ys)
    return shapely.Polygon(np.column_stack([lon, lat]))


def test_binary_layer_becomes_cell_coverage_fraction(tmp_path, spec):
    # 0.2 x 0.2 deg patch: west half = 1000 (mapped unit), east half = 0.
    n = int(round(0.2 / RES))
    arr = np.zeros((n, n), dtype="int32")
    arr[:, : n // 2] = 1000
    lon0, lat1 = 134.0, -19.0
    src = make_raster(tmp_path / "bin.tif", lon0, lat1, arr)
    out = warp_to_grid(src, spec) / 1000.0

    split = lon0 + (n // 2) * RES
    raster_box = shapely.box(lon0, lat1 - n * RES, lon0 + n * RES, lat1)
    unit_box = shapely.box(lon0, lat1 - n * RES, split, lat1)
    checked = {"full": 0, "empty": 0, "partial": 0}
    for row in range(spec.nrows):
        for col in range(spec.ncols):
            v = out[row, col]
            if np.isnan(v):
                continue
            poly = cell_lonlat_polygon(spec, row, col)
            if not raster_box.contains(poly):
                continue  # skip cells clipped by the patch edge
            expected = poly.intersection(unit_box).area / poly.area
            assert v == pytest.approx(expected, abs=0.03)
            checked["full" if expected > 0.999 else "empty" if expected < 0.001 else "partial"] += 1
    assert all(checked.values()), checked  # we really tested all three situations
    # cells far outside the patch have no source data -> NaN (not 0)
    r, c = spec.xy_to_rowcol(*spec.lonlat_to_xy(138.0, -16.0))
    assert np.isnan(out[r, c])


def test_zero_is_missing_excluded_from_average(tmp_path, spec):
    n = int(round(0.2 / RES))
    arr = np.zeros((n, n), dtype="int32")
    arr[:, : n // 2] = 500  # west half has data (500), east half is "missing" (0)
    src = make_raster(tmp_path / "cont.tif", 134.0, -19.0, arr)
    out = warp_to_grid(src, spec, src_nodata=0)
    vals = out[np.isfinite(out)]
    assert vals.size and np.allclose(vals, 500)  # zeros never dilute the mean
    plain = warp_to_grid(src, spec)  # without the missing rule zeros DO dilute it
    assert np.nanmin(plain) < 500


def test_validation_catches_problems():
    cfg = load_yaml("features")
    cols = [feature_column(e) for e in feature_entries(cfg)]
    df = pd.DataFrame({c: [0.1, 0.2] for c in cols})
    df.insert(0, "cell_id", ["c_0_0", "c_0_1"])
    assert validate_feature_table(df, cfg) == []
    bad = df.copy()
    bad["S2"] = [1.5, 0.2]  # out of range
    bad["P1"] = [np.nan, 0.2]  # NaN in a layer without a missing rule
    bad["T1a"] = [0.9, 0.9]  # breaks declared duplicate_of S4
    probs = " | ".join(validate_feature_table(bad, cfg))
    assert "S2" in probs and "P1" in probs and "T1a" in probs
    ok_nan = df.copy()
    ok_nan["D3"] = [np.nan, 0.3]  # allowed: zero_is_missing layer
    assert validate_feature_table(ok_nan, cfg) == []


def test_ml_features_use_each_layer_once():
    cfg = load_yaml("features")
    ml = ml_feature_columns(cfg)
    assert "T1a" not in ml and "S4" in ml
    assert len(ml) == len(feature_entries(cfg)) - 1 == 30
    cfg2 = copy.deepcopy(cfg)
    cfg2["ml"]["drop_duplicates"] = False
    assert "T1a" in ml_feature_columns(cfg2)


FEATS = REPO_ROOT / "data/processed/features.parquet"


@pytest.mark.skipif(not FEATS.exists(), reason="feature table not built")
def test_real_feature_table():
    cfg = load_yaml("features")
    df = pd.read_parquet(FEATS)
    grid = pd.read_parquet(REPO_ROOT / "data/processed/grid.parquet", columns=["cell_id"])
    assert len(df) == len(grid) and set(df.cell_id) == set(grid.cell_id)
    assert validate_feature_table(df, cfg) == []
    nan_cols = [c for c in df.columns if df[c].isna().any()]
    assert set(nan_cols) <= {"D3", "P3"}
    assert (df["footprint_frac"] > 0).all() and (df["footprint_frac"] <= 1 + 1e-9).all()
    deny = ("IOCG_", "deposit", "label", "dist_", "density")
    assert not [c for c in df.columns if any(d.lower() in c.lower() for d in deny)]
