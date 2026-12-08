"""Pre-render map overlays (PNG + geographic bounds) and deposit GeoJSON for the API / MapLibre.

MapLibre image sources stretch a PNG linearly between four lon/lat corners in Web Mercator, so each
2 km EPSG:3577 grid is warped (nearest neighbour - values are never blended) to an EPSG:3857 raster whose
bounds form a lon/lat rectangle. Colour-blind-safe palettes (viridis / cividis; Okabe-Ito for confidence).

Outputs: data/outputs/layers/{name}.png, data/outputs/layers/layers.json, data/outputs/layers/deposits.geojson
Usage: python scripts/render_layers.py
"""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.colors as mcolors  # noqa: E402
import matplotlib.image as mimage  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib import colormaps  # noqa: E402
from osgeo import gdal, osr  # noqa: E402
from pyproj import Transformer  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.models.baseline import COMPONENTS  # noqa: E402
from src.preprocessing.grid import build_grid_spec  # noqa: E402
from src.utils.config import REPO_ROOT, load_yaml  # noqa: E402

gdal.UseExceptions()
log = logging.getLogger("render_layers")
OUT = REPO_ROOT / "data/outputs"
CONF_COLOURS = {"high": "#0072B2", "medium": "#E69F00", "low": "#D55E00"}  # Okabe-Ito


def layer_specs(t: pd.DataFrame) -> list[dict]:
    q = t.score.quantile([0.5, 0.8, 0.9, 0.95, 0.99]).round(1).to_dict()
    score_note = (
        "Colour = regional percentile of the baseline prospectivity score (relative ranking, not "
        "probability). Score at percentile: " + ", ".join(f"p{int(k * 100)}={v}" for k, v in q.items())
    )
    specs = [
        {
            "name": "score",
            "title": "Prospectivity score (baseline, primary)",
            "column": "percentile",
            "kind": "continuous",
            "cmap": "viridis",
            "vmin": 0,
            "vmax": 100,
            "unit": "regional percentile",
            "description": score_note,
        },
        *[
            {
                "name": f"component_{c}",
                "title": f"{c.capitalize()} component (baseline)",
                "column": f"comp_{c}",
                "kind": "continuous",
                "cmap": "viridis",
                "vmin": 0,
                "vmax": 1,
                "unit": "component score 0-1",
                "description": f"Fuzzy-OR {c} evidence, clipped to [epsilon, 1].",
            }
            for c in COMPONENTS
        ],
        {
            "name": "model_A",
            "title": "Model A (data-driven comparison)",
            "column": "pct_A",
            "kind": "continuous",
            "cmap": "viridis",
            "vmin": 0,
            "vmax": 100,
            "unit": "regional percentile",
            "description": "Logistic regression on 30 layers; comparison only "
            "(does not transfer between districts).",
        },
        {
            "name": "model_B",
            "title": "Model B (data-driven comparison)",
            "column": "pct_B",
            "kind": "continuous",
            "cmap": "viridis",
            "vmin": 0,
            "vmax": 100,
            "unit": "regional percentile",
            "description": "Logistic regression on the 4 baseline components; comparison only.",
        },
        {
            "name": "model_PUBAG",
            "title": "PU bagging (experimental comparison)",
            "column": "pct_PUBAG",
            "kind": "continuous",
            "cmap": "viridis",
            "vmin": 0,
            "vmax": 100,
            "unit": "regional percentile",
            "description": "Mean of 20 logistic regressions, each trained on all positives and a 20:1 "
            "sample of "
            "unlabelled background; relative ranking, not probability. Not selected as the served score "
            "(reports/validation.md).",
        },
        {
            "name": "pubag_disagreement",
            "title": "PU bagging ensemble disagreement",
            "column": "pubag_pct_std",
            "kind": "continuous",
            "cmap": "cividis",
            "vmin": 0,
            "vmax": 25,
            "unit": "percentile points (std across 20 members)",
            "description": "How much the 20 PU-bagging members disagree on the cell's regional percentile. "
            "Not calibrated predictive uncertainty and not survey coverage.",
        },
        {
            "name": "uncertainty",
            "title": "Model A refit spread",
            "column": "pct_std",
            "kind": "continuous",
            "cmap": "cividis",
            "vmin": 0,
            "vmax": 25,
            "unit": "percentile points (std over 55 refits)",
            "description": "Instability of the data-driven ranking under refitting; not extrapolation risk.",
        },
        {
            "name": "confidence",
            "title": "Coverage / confidence",
            "column": "confidence",
            "kind": "categorical",
            "categories": CONF_COLOURS,
            "unit": "confidence level",
            "description": "Missing/thin layers, edge cells, validation distance, refit spread, model "
            "disagreement; offshore (approximate Gulf polygon) is always low.",
        },
    ]
    return specs


def grid_array(t: pd.DataFrame, values: np.ndarray, spec, fill=np.nan) -> np.ndarray:
    arr = np.full((spec.nrows, spec.ncols), fill, dtype="float64")
    arr[t.row.to_numpy(), t.col.to_numpy()] = values
    return arr


def warp_to_mercator(arr: np.ndarray, spec, res: float) -> tuple[np.ndarray, tuple]:
    """Nearest-neighbour warp EPSG:3577 grid -> EPSG:3857. Returns (array, (xmin, ymin, xmax, ymax))."""
    drv = gdal.GetDriverByName("MEM")
    src = drv.Create("", spec.ncols, spec.nrows, 1, gdal.GDT_Float64)
    src.SetGeoTransform((spec.x_min, spec.cell, 0, spec.y_max, 0, -spec.cell))
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(3577)
    src.SetProjection(srs.ExportToWkt())
    band = src.GetRasterBand(1)
    band.SetNoDataValue(np.nan)
    band.WriteArray(arr)
    dst = gdal.Warp(
        "",
        src,
        format="MEM",
        dstSRS="EPSG:3857",
        xRes=res,
        yRes=res,
        resampleAlg="near",
        srcNodata=np.nan,
        dstNodata=np.nan,
        targetAlignedPixels=True,
    )
    gt = dst.GetGeoTransform()
    out = dst.GetRasterBand(1).ReadAsArray()
    bounds = (gt[0], gt[3] + gt[5] * dst.RasterYSize, gt[0] + gt[1] * dst.RasterXSize, gt[3])
    return out, bounds


def colourise(arr: np.ndarray, s: dict, alpha: float) -> np.ndarray:
    rgba = np.zeros(arr.shape + (4,), dtype="float64")
    ok = np.isfinite(arr)
    if s["kind"] == "continuous":
        norm = mcolors.Normalize(s["vmin"], s["vmax"], clip=True)
        rgba[ok] = colormaps[s["cmap"]](norm(arr[ok]))
    else:
        cols = np.array([mcolors.to_rgba(c) for c in s["categories"].values()])
        rgba[ok] = cols[arr[ok].astype(int)]
    rgba[ok, 3] = alpha
    return rgba


def legend(s: dict) -> dict:
    if s["kind"] == "categorical":
        return {
            "type": "categorical",
            "items": [{"label": k, "color": v} for k, v in s["categories"].items()],
        }
    cmap = colormaps[s["cmap"]]
    stops = np.linspace(0, 1, 6)
    return {
        "type": "continuous",
        "palette": s["cmap"],
        "min": s["vmin"],
        "max": s["vmax"],
        "unit": s["unit"],
        "stops": [
            {
                "value": round(float(s["vmin"] + v * (s["vmax"] - s["vmin"])), 3),
                "color": mcolors.to_hex(cmap(v)),
            }
            for v in stops
        ],
    }


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    spec = build_grid_spec(load_yaml("grid"))
    ecfg = load_yaml("explanations")["layers"]
    t = pd.read_parquet(OUT / "cell_table.parquet")
    out_dir = OUT / "layers"
    out_dir.mkdir(parents=True, exist_ok=True)
    to_ll = Transformer.from_crs("EPSG:3857", "EPSG:4326", always_xy=True)
    index = []
    for s in layer_specs(t):
        vals = (
            t[s["column"]].map({k: i for i, k in enumerate(s["categories"])}).to_numpy("float64")
            if s["kind"] == "categorical"
            else t[s["column"]].to_numpy("float64")
        )
        merc, (x0, y0, x1, y1) = warp_to_mercator(grid_array(t, vals, spec), spec, ecfg["resolution_m"])
        mimage.imsave(out_dir / f"{s['name']}.png", colourise(merc, s, ecfg["alpha"]))
        lon0, lon1 = to_ll.transform(x0, y0)[0], to_ll.transform(x1, y1)[0]
        lat0, lat1 = to_ll.transform(x0, y0)[1], to_ll.transform(x1, y1)[1]
        index.append(
            {
                "name": s["name"],
                "title": s["title"],
                "description": s["description"],
                "url": f"/layers/{s['name']}.png",
                "crs": "EPSG:3857 image, bounds in lon/lat",
                "bounds": [lon0, lat0, lon1, lat1],
                "coordinates": [[lon0, lat1], [lon1, lat1], [lon1, lat0], [lon0, lat0]],
                "mercator_bounds": [x0, y0, x1, y1],
                "width": merc.shape[1],
                "height": merc.shape[0],
                "legend": legend(s),
            }
        )
        log.info("layer %-22s %dx%d px", s["name"], merc.shape[1], merc.shape[0])
    (out_dir / "layers.json").write_text(json.dumps(index, indent=2, allow_nan=False), encoding="utf-8")

    known = pd.read_parquet(REPO_ROOT / "data/processed/known_deposits.parquet")
    known = known.astype(object).where(known.notna(), None)  # empty Appendix A fields -> JSON null, not NaN
    feats = [
        {
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [float(r.lon), float(r.lat)]},
            "properties": {
                "name": r.deposit,
                "eno": r.eno,
                "principal_group": r.principal_group,
                "principal_type": r.principal_type,
                "strict_iocg": bool(r.strict_iocg),
                "cell_id": r.cell_id,
            },
        }
        for r in known.itertuples()
    ]
    (out_dir / "deposits.geojson").write_text(
        json.dumps({"type": "FeatureCollection", "features": feats}, allow_nan=False), encoding="utf-8"
    )
    log.info("deposits.geojson: %d features (%d strict IOCG)", len(feats), int(sum(known.strict_iocg)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
