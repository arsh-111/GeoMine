"""Resample GA's potential maps (comprehensive IOCG_Final*, consistently-mapped IOCG_C*) to the 2 km grid.

Comparison/visualisation only (rule 1). Output: data/processed/ga_reference.parquet
Usage: python scripts/build_ga_reference.py
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.features.ga_reference import build_ga_reference  # noqa: E402
from src.preprocessing.grid import build_grid_spec  # noqa: E402
from src.utils.config import REPO_ROOT, load_yaml  # noqa: E402

log = logging.getLogger("ga_reference")
PKG = REPO_ROOT / "data/raw/130587_00_1/TISA_IOCG_Prospectivity"


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    spec = build_grid_spec(load_yaml("grid"))
    cells = pd.read_parquet(REPO_ROOT / "data/processed/grid.parquet", columns=["cell_id", "row", "col"])
    ref = build_ga_reference(
        load_yaml("features"), spec, cells, lambda cont, lyr: f'OpenFileGDB:"{PKG / cont}":{lyr}'
    )
    bad = [c for c in ref.columns[1:] if ref[c].isna().any()]
    for c in ref.columns[1:]:
        log.info("%-22s nan=%d min=%.4f max=%.4f", c, int(ref[c].isna().sum()), ref[c].min(), ref[c].max())
    if bad:
        log.error("GA reference columns with NaN cells: %s", bad)
        return 1
    ref.to_parquet(REPO_ROOT / "data/processed/ga_reference.parquet", index=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
