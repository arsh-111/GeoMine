"""GA potential maps on the 2 km grid - COMPARISON / VISUALISATION ONLY (CLAUDE.md rule 1).

These columns live in a separate table (data/processed/ga_reference.parquet) with a ``ga_`` prefix; they are
never joined into the feature table or passed to any model (enforced by tests/test_pu_training.py and
tests/test_ga_reference.py). Resampled with GDAL ``average`` exactly like the input layers.
"""

from __future__ import annotations

import pandas as pd

from src.features.build_features import warp_to_grid
from src.preprocessing.grid import GridSpec

GA_PREFIX = "ga_"


def build_ga_reference(audit_cfg: dict, spec: GridSpec, cells: pd.DataFrame, layer_path) -> pd.DataFrame:
    """One ``ga_<layer>`` column per baseline_only layer in configs/features.yaml."""
    base = audit_cfg["layer_audit"]["baseline_only"]
    rows, cols = cells["row"].to_numpy(), cells["col"].to_numpy()
    out = {"cell_id": cells["cell_id"].to_numpy()}
    for layer in base["layers"]:
        arr = warp_to_grid(layer_path(base["container"], layer), spec)  # band NoData (3.4e38) honoured
        out[GA_PREFIX + layer] = arr[rows, cols]
    return pd.DataFrame(out)
