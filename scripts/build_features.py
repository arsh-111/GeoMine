"""Build the per-cell feature table (2 km grid) from the canonical GA input rasters.

Inputs: data/processed/grid.parquet, configs/features.yaml, configs/grid.yaml, IOCG_Input_Data.gdb
Outputs: data/processed/features.parquet, data/processed/features_meta.json, reports/feature_summary.md
Exit 1 if any data-validation check fails (loud, never silent).
Usage: python scripts/build_features.py
"""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.features.build_features import (  # noqa: E402
    build_feature_table,
    feature_column,
    footprint_fraction,
    ml_feature_columns,
    validate_feature_table,
)
from src.features.layer_audit import feature_entries  # noqa: E402
from src.preprocessing.grid import build_grid_spec, footprint_xy  # noqa: E402
from src.utils.config import REPO_ROOT, REPORTS_DIR, load_yaml  # noqa: E402
from src.utils.report import md_table  # noqa: E402

log = logging.getLogger("features")
PKG = REPO_ROOT / "data/raw/130587_00_1/TISA_IOCG_Prospectivity"


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    cfg, gcfg = load_yaml("features"), load_yaml("grid")
    spec = build_grid_spec(gcfg)
    cells = pd.read_parquet(REPO_ROOT / "data/processed/grid.parquet", columns=["cell_id", "row", "col"])

    feats, meta = build_feature_table(cfg, spec, cells, lambda cont, lyr: f'OpenFileGDB:"{PKG / cont}":{lyr}')
    feats["footprint_frac"] = footprint_fraction(cells, spec, footprint_xy(gcfg))
    problems = validate_feature_table(feats, cfg)
    for p in problems:
        log.error("VALIDATION: %s", p)
    if problems:
        return 1

    out = REPO_ROOT / "data/processed"
    feats.to_parquet(out / "features.parquet", index=False)
    (out / "features_meta.json").write_text(
        json.dumps(
            {"columns": meta, "ml_feature_columns": ml_feature_columns(cfg), "grid": spec.metadata()},
            indent=2,
        ),
        encoding="utf-8",
    )

    rows = []
    for e in feature_entries(cfg):
        c = feature_column(e)
        v = feats[c]
        rows.append(
            {
                "column": c,
                "component": e["component"],
                "kind": e["kind"],
                "mean": round(float(v.mean()), 4),
                "frac_cells_>0": round(float((v > 0).mean()), 4),
                "n_missing": int(v.isna().sum()),
                "in_ml": c in ml_feature_columns(cfg),
            }
        )
    ff = feats["footprint_frac"]
    lines = [
        "# Feature table summary",
        "",
        f"{len(feats):,} valid cells x {len(meta)} feature columns (+ `footprint_frac`). "
        "Binary layers = fraction of the 2 km cell covered; ordinal/continuous = cell mean; all scaled 0..1. "
        "Resampling: GDAL `average` from ~90 m EPSG:4283 to the 2 km EPSG:3577 grid.",
        "",
        f"Partial edge cells (footprint_frac < 0.999): {int((ff < 0.999).sum()):,}; "
        f"min footprint_frac = {ff.min():.3f}.",
        "",
        f"ML feature columns ({len(ml_feature_columns(cfg))}): duplicates dropped = "
        f"{[feature_column(e) for e in feature_entries(cfg) if e.get('duplicate_of')]}.",
        "",
        *md_table(pd.DataFrame(rows)),
    ]
    (REPORTS_DIR / "feature_summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    log.info(
        "features: %d cells, %d columns, missing D3=%d P3=%d",
        len(feats),
        len(meta),
        int(np.isnan(feats["D3"]).sum()),
        int(np.isnan(feats["P3"]).sum()),
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
