"""Artefact loading (once, at startup). Missing artefacts -> store.ready False (API answers 503)."""

from __future__ import annotations

import json
import logging
from pathlib import Path

import numpy as np
import pandas as pd

from src.explanations.drivers import layer_catalogue
from src.preprocessing.grid import GridSpec, build_grid_spec
from src.utils.config import REPO_ROOT, load_yaml

log = logging.getLogger("api.store")

REQUIRED = (
    "outputs/cell_table.parquet",
    "outputs/manifest.json",
    "outputs/layers/layers.json",
    "outputs/layers/deposits.geojson",
    "outputs/failure_cases.json",
)


class ArtefactStore:
    def __init__(self, data_dir: Path | None = None):
        self.data_dir = Path(data_dir) if data_dir else REPO_ROOT / "data"
        self.missing = [p for p in REQUIRED if not (self.data_dir / p).is_file()]
        self.error: str | None = None
        self.fcfg = load_yaml("features")
        self.ecfg = load_yaml("explanations")
        self.sources = load_yaml("data_sources")
        self.spec: GridSpec = build_grid_spec(load_yaml("grid"))
        self.catalogue = layer_catalogue(self.fcfg)
        self.eps = float(self.fcfg["baseline"]["epsilon"])
        if self.missing:
            log.error(
                "missing artefacts in %s: %s - run `python scripts/run_all.py` first",
                self.data_dir,
                self.missing,
            )
            return
        try:
            self._load()
        except Exception as exc:  # corrupt artefact: report as not ready, never crash the server
            self.error = f"{type(exc).__name__}: {exc}"
            log.exception("failed to load artefacts")

    @property
    def ready(self) -> bool:
        return not self.missing and self.error is None

    def _load(self) -> None:
        out = self.data_dir / "outputs"
        self.table = pd.read_parquet(out / "cell_table.parquet")
        self.manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
        self.layers = {
            d["name"]: d for d in json.loads((out / "layers/layers.json").read_text(encoding="utf-8"))
        }
        self.layer_dir = out / "layers"
        self.deposits_geojson = json.loads((out / "layers/deposits.geojson").read_text(encoding="utf-8"))
        self.failure_cases = json.loads((out / "failure_cases.json").read_text(encoding="utf-8"))
        self.index = np.full((self.spec.nrows, self.spec.ncols), -1, dtype=np.int64)
        self.index[self.table.row.to_numpy(), self.table.col.to_numpy()] = np.arange(len(self.table))
        t = self.table
        self.order = np.lexsort(
            (
                t.row.to_numpy() * 100_000 + t.col.to_numpy(),
                t.pct_std.to_numpy(),
                -t.pct_A.to_numpy(),
                -t.score.to_numpy(),
            )
        )
        self.pubag_order = (
            np.lexsort(
                (
                    t.row.to_numpy() * 100_000 + t.col.to_numpy(),
                    t.pubag_pct_std.to_numpy(),
                    -t.pct_PUBAG.to_numpy(),
                )
            )
            if "pct_PUBAG" in t.columns
            else None
        )
        self.xy = t[["x", "y"]].to_numpy()
        log.info(
            "loaded %d cells, %d layers, versions %s",
            len(t),
            len(self.layers),
            self.manifest["model_versions"],
        )

    def locate(self, lat: float, lon: float) -> int | None:
        """Table row of the valid cell containing (lat, lon), or None."""
        cid = self.spec.lonlat_to_cell(lon, lat)
        if cid is None:
            return None
        r, c = self.spec.parse_cell_id(cid)
        i = int(self.index[r, c])
        return i if i >= 0 else None
