"""Spatial fold tests (CLAUDE.md §12): >= 50 km blocks, disjoint train/test, buffer, positives spread."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.models.spatial_cv import (
    assign_folds,
    background_mask,
    block_ids,
    district_split,
    fold_of_cells,
    make_splits,
    random_folds,
    within_distance,
)
from src.utils.config import REPO_ROOT, load_yaml

CV = load_yaml("cv")


def toy_grid(n=60):
    r, c = np.meshgrid(np.arange(n), np.arange(n), indexing="ij")
    r, c = r.ravel(), c.ravel()
    xy = np.column_stack([c * 2000.0, -r * 2000.0])
    return r, c, xy


def test_block_size_is_at_least_50km():
    block_cells = CV["blocks"]["size_m"] // load_yaml("grid")["cell_size_m"]
    assert CV["blocks"]["size_m"] >= 50_000 and block_cells * 2000 == CV["blocks"]["size_m"]
    r, c, _ = toy_grid()
    b = block_ids(r, c, block_cells)
    for bid in np.unique(b)[:5]:
        rr, cc = r[b == bid], c[b == bid]
        assert rr.max() - rr.min() + 1 <= block_cells and cc.max() - cc.min() + 1 <= block_cells


def test_positive_blocks_balanced_across_folds():
    blocks = np.repeat(np.arange(12), 10)
    y = np.zeros(120, int)
    counts = [5, 5, 3, 2, 2, 2, 1, 1, 1, 1, 1, 1]  # the real per-block positive counts
    for b, k in enumerate(counts):
        y[b * 10 : b * 10 + k] = 1
    m = assign_folds(blocks, y, 5, seed=0)
    f = fold_of_cells(blocks, m)
    per_fold = np.bincount(f, weights=y, minlength=5)
    assert per_fold.tolist() == [5, 5, 5, 5, 5]
    assert all(m[b] == m[blocks[0]] for b in blocks[:10])  # a block never splits


def test_splits_disjoint_and_buffer_respected():
    r, c, xy = toy_grid()
    blocks = block_ids(r, c, 25)
    y = np.zeros(len(r), int)
    y[::97] = 1
    fold = fold_of_cells(blocks, assign_folds(blocks, y, 3, seed=1))
    for sp in make_splits(fold, xy, 10_000):
        assert not (sp.train & sp.test).any()
        assert not within_distance(xy[sp.train], xy[sp.test], 10_000 - 1).any()
        assert within_distance(xy[sp.buffer_removed], xy[sp.test], 10_000).all()


def test_background_excludes_cells_near_training_positives_and_all_positives():
    r, c, xy = toy_grid(30)
    y = np.zeros(len(r), int)
    y[0] = 1
    train = np.ones(len(r), bool)
    bg = background_mask(train, y, xy, 10_000)
    assert not bg[y == 1].any()
    assert not within_distance(xy[bg], xy[y == 1], 10_000 - 1).any()
    assert bg.sum() > 0


def test_district_split_and_random_folds():
    assert district_split(np.array([134.0, 137.0, 140.5]), 137.0).tolist() == [0, 1, 1]
    f = random_folds(1000, 5, seed=0)
    assert np.bincount(f).tolist() == [200] * 5


LABELS = REPO_ROOT / "data/processed/labels_strict.parquet"


@pytest.mark.skipif(not LABELS.exists(), reason="labels not built")
def test_real_folds_have_positives_and_respect_buffer():
    g = pd.read_parquet(REPO_ROOT / "data/processed/grid.parquet")
    lab = pd.read_parquet(LABELS)
    y = g.cell_id.isin(lab.cell_id).to_numpy().astype(int)
    blocks = block_ids(g.row.to_numpy(), g.col.to_numpy(), CV["blocks"]["size_m"] // 2000)
    fold = fold_of_cells(blocks, assign_folds(blocks, y, CV["folds"]["k"], CV["seed"]))
    assert all(np.bincount(fold, weights=y) >= 1)
    xy = g[["x", "y"]].to_numpy()
    for sp in make_splits(fold, xy, CV["buffer_m"]):
        assert not (sp.train & sp.test).any()
        assert not within_distance(xy[sp.train], xy[sp.test], CV["buffer_m"] - 1).any()
