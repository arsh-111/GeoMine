"""Overlay alignment: the PNG pixel at a cell centre shows that cell's value (EPSG:3577 -> 3857 warp)."""

from __future__ import annotations

import json

import matplotlib.colors as mcolors
import matplotlib.image as mimage
import numpy as np
import pandas as pd
import pytest
from matplotlib import colormaps
from pyproj import Transformer

from src.utils.config import REPO_ROOT

LAYERS = REPO_ROOT / "data/outputs/layers"
pytestmark = pytest.mark.skipif(not (LAYERS / "layers.json").exists(), reason="layers not rendered")


def pixel_at(meta: dict, lon: np.ndarray, lat: np.ndarray):
    x, y = Transformer.from_crs("EPSG:4326", "EPSG:3857", always_xy=True).transform(lon, lat)
    x0, y0, x1, y1 = meta["mercator_bounds"]
    col = np.floor((x - x0) / (x1 - x0) * meta["width"]).astype(int)
    row = np.floor((y1 - y) / (y1 - y0) * meta["height"]).astype(int)
    return row, col


@pytest.fixture(scope="module")
def setup():
    index = {d["name"]: d for d in json.loads((LAYERS / "layers.json").read_text(encoding="utf-8"))}
    t = pd.read_parquet(
        REPO_ROOT / "data/outputs/cell_table.parquet",
        columns=["lon", "lat", "percentile", "comp_deposition", "confidence"],
    )
    return index, t.sample(300, random_state=0)


@pytest.mark.parametrize(
    "name,col,vmax", [("score", "percentile", 100), ("component_deposition", "comp_deposition", 1)]
)
def test_continuous_overlay_pixels_match_cells(setup, name, col, vmax):
    index, s = setup
    img = mimage.imread(LAYERS / f"{name}.png")
    r, c = pixel_at(index[name], s.lon.to_numpy(), s.lat.to_numpy())
    got = img[r, c, :3]
    want = colormaps["viridis"](np.clip(s[col].to_numpy() / vmax, 0, 1))[:, :3]
    assert np.mean(np.abs(got - want).max(axis=1) < 3 / 255) > 0.99


def test_confidence_overlay_categories(setup):
    index, s = setup
    img = mimage.imread(LAYERS / "confidence.png")
    r, c = pixel_at(index["confidence"], s.lon.to_numpy(), s.lat.to_numpy())
    cols = {
        it["label"]: np.array(mcolors.to_rgb(it["color"])) for it in index["confidence"]["legend"]["items"]
    }
    want = np.stack([cols[v] for v in s.confidence])
    assert np.mean(np.abs(img[r, c, :3] - want).max(axis=1) < 3 / 255) > 0.99


def test_outside_grid_is_transparent(setup):
    index, _ = setup
    img = mimage.imread(LAYERS / "score.png")
    assert img[0, 0, 3] == 0 and img.shape[2] == 4
