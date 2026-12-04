"""Build the locked 2 km EPSG:3577 grid + valid-cell mask.

Outputs: data/processed/grid.parquet, data/processed/grid_meta.json, reports/grid_meta.json
Usage: python scripts/build_grid.py
"""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.preprocessing.grid import build_grid_spec, build_grid_table  # noqa: E402
from src.utils.config import REPO_ROOT, REPORTS_DIR, load_yaml  # noqa: E402

log = logging.getLogger("grid")


def check_footprint_against_raster(cfg: dict) -> dict:
    """Compare the configured footprint with the real canonical raster geotransform (if downloaded)."""
    gdb = REPO_ROOT / "data/raw/130587_00_1/TISA_IOCG_Prospectivity/IOCG_Input_Data.gdb"
    if not gdb.exists():
        return {"status": "not_run (raw data absent)"}
    from osgeo import gdal

    gdal.UseExceptions()
    ds = gdal.Open(f'OpenFileGDB:"{gdb}":D3_norm_int')
    gt = ds.GetGeoTransform()
    real = {
        "lon_min": gt[0],
        "lon_max": gt[0] + gt[1] * ds.RasterXSize,
        "lat_min": gt[3] + gt[5] * ds.RasterYSize,
        "lat_max": gt[3],
    }
    diff = {k: abs(real[k] - cfg["footprint"][k]) for k in real}
    ok = max(diff.values()) < 1e-6
    return {
        "status": "passed" if ok else "FAILED",
        "raster_bounds": real,
        "max_abs_diff_deg": max(diff.values()),
    }


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    cfg = load_yaml("grid")
    spec = build_grid_spec(cfg)
    table = build_grid_table(spec)
    fp_check = check_footprint_against_raster(cfg)
    if fp_check["status"] == "FAILED":
        log.error("Configured footprint does not match the raster: %s", fp_check)
        return 1
    meta = spec.metadata()
    meta.update(
        n_cells_rectangle=spec.nrows * spec.ncols,
        n_valid_cells=len(table),
        footprint_check=fp_check,
        sea_mask=None,
        sea_mask_note="Gulf of Carpentaria cells are NOT masked: no reliable data-derived coastline "
        "in the primary files (reports/sea_boundary_probe.md).",
    )
    out_dir = REPO_ROOT / "data" / "processed"
    out_dir.mkdir(parents=True, exist_ok=True)
    table.to_parquet(out_dir / "grid.parquet", index=False)
    for p in (out_dir / "grid_meta.json", REPORTS_DIR / "grid_meta.json"):
        p.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    log.info(
        "Grid %d rows x %d cols, origin (x_min=%.0f, y_max=%.0f), %d valid cells; footprint check: %s",
        spec.nrows,
        spec.ncols,
        spec.x_min,
        spec.y_max,
        len(table),
        fp_check["status"],
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
