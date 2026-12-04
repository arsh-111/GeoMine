"""Phase 1 environment smoke test (CLAUDE.md §5).

1. Print GDAL / rasterio / pyogrio versions; FAIL LOUDLY (exit 1) if GDAL < 3.7.
2. Confirm the OpenFileGDB driver advertises raster support.
3. If the GA geodatabase has been extracted, open one raster *inside* it and read a block.
   If it has not been downloaded yet, report that step as NOT YET RUN (exit 3) unless
   --skip-gdb is given.

Writes reports/smoke_test_gdal.json.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
MIN_GDAL = (3, 7)


def find_gdbs(root: Path) -> list[Path]:
    return sorted(p for p in root.rglob("*.gdb") if p.is_dir())


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-gdb", action="store_true", help="only check versions/drivers")
    args = ap.parse_args()

    from osgeo import gdal

    gdal.UseExceptions()
    out: dict = {"checks": {}}
    ver = gdal.__version__
    out["gdal_version"] = ver
    try:
        import rasterio

        out["rasterio"] = f"{rasterio.__version__} (GDAL {rasterio.__gdal_version__})"
    except Exception as exc:
        out["rasterio"] = f"IMPORT FAILED: {exc}"
    try:
        import pyogrio

        out["pyogrio"] = f"{pyogrio.__version__} (GDAL {pyogrio.__gdal_version_string__})"
    except Exception as exc:
        out["pyogrio"] = f"IMPORT FAILED: {exc}"
    print(f"GDAL {ver} | rasterio {out['rasterio']} | pyogrio {out['pyogrio']}")

    major, minor = (int(x) for x in ver.split(".")[:2])
    ok_ver = (major, minor) >= MIN_GDAL
    out["checks"]["gdal_ge_3_7"] = "passed" if ok_ver else "FAILED"
    if not ok_ver:
        print(f"FAIL: GDAL {ver} < 3.7 - rasters inside a File Geodatabase cannot be read.", file=sys.stderr)

    drv = gdal.GetDriverByName("OpenFileGDB")
    raster_cap = bool(drv and drv.GetMetadataItem("DCAP_RASTER") == "YES")
    out["checks"]["openfilegdb_raster_driver"] = "passed" if raster_cap else "FAILED"
    print(f"OpenFileGDB raster capability: {raster_cap}")

    exit_code = 0 if (ok_ver and raster_cap) else 1
    if args.skip_gdb:
        out["checks"]["gdb_raster_open"] = "not_run (--skip-gdb)"
    else:
        gdbs = find_gdbs(REPO_ROOT / "data" / "raw")
        if not gdbs:
            out["checks"]["gdb_raster_open"] = "not_run (no .gdb under data/raw - run download first)"
            print("gdb raster open: NOT YET RUN (no geodatabase found)")
            exit_code = exit_code or 3
        else:
            gdb = gdbs[0]
            out["gdb"] = str(gdb.relative_to(REPO_ROOT))
            try:
                ds = gdal.OpenEx(str(gdb), gdal.OF_RASTER)
                subs = ds.GetSubDatasets() if ds else []
                target = subs[0][0] if subs else str(gdb)
                rds = gdal.Open(target)
                band = rds.GetRasterBand(1)
                bx, by = band.GetBlockSize()
                arr = band.ReadAsArray(0, 0, min(bx, rds.RasterXSize), min(by, rds.RasterYSize))
                out["raster_test"] = {
                    "n_raster_subdatasets": len(subs),
                    "opened": target,
                    "size": [rds.RasterXSize, rds.RasterYSize, rds.RasterCount],
                    "dtype": gdal.GetDataTypeName(band.DataType),
                    "block_read_shape": list(arr.shape),
                }
                out["checks"]["gdb_raster_open"] = "passed"
                print(f"gdb raster open: PASSED - {target} {rds.RasterXSize}x{rds.RasterYSize}")
            except Exception as exc:
                out["checks"]["gdb_raster_open"] = f"FAILED: {type(exc).__name__}: {exc}"
                print(f"gdb raster open: FAILED - {exc}", file=sys.stderr)
                exit_code = 1

    (REPO_ROOT / "reports").mkdir(exist_ok=True)
    (REPO_ROOT / "reports" / "smoke_test_gdal.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
