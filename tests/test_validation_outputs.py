"""Real-data checks on Phase 3 outputs (skipped until scripts/train_evaluate.py has run)."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from src.utils.config import REPO_ROOT, load_yaml

OOF = REPO_ROOT / "data/outputs/oof_scores.parquet"
pytestmark = pytest.mark.skipif(not OOF.exists(), reason="validation outputs not built")


def test_oof_table_is_complete_and_folds_balanced():
    oof = pd.read_parquet(OOF)
    labels = pd.read_parquet(REPO_ROOT / "data/processed/labels_strict.parquet")
    assert len(oof) == len(pd.read_parquet(REPO_ROOT / "data/processed/grid.parquet", columns=["cell_id"]))
    assert set(oof.cell_id[oof.label == 1]) == set(labels.cell_id)  # label column is the label, not Albers y
    assert np.isfinite(oof.filter(like="oof").to_numpy()).all()
    assert np.bincount(oof.fold, weights=oof.label).min() >= 1
    # a 50 km block never spans two folds
    assert (oof.groupby("block").fold.nunique() == 1).all()


def test_headline_counts_and_no_probability_wording():
    meta = json.loads((REPO_ROOT / "data/outputs/validation_meta.json").read_text(encoding="utf-8"))
    assert meta["n_positive_cells"] == 25 and meta["block_km"] >= 50
    text = (REPO_ROOT / "reports/validation.md").read_text(encoding="utf-8").lower()
    assert "probability of" not in text


def test_ga_columns_not_in_model_inputs():
    from src.features.build_features import ml_feature_columns

    ga = pd.read_parquet(REPO_ROOT / "data/processed/ga_reference.parquet").columns
    assert not set(ga[1:]) & set(ml_feature_columns(load_yaml("features")))
