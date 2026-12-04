"""Spatial block cross-validation (CLAUDE.md rule 3): >= 50 km blocks, buffered train/test separation.

All functions work on cell-level arrays (row, col, x, y in EPSG:3577 metres, y = positive flag) and return
boolean masks / integer fold ids. Distances are centre-to-centre in metres (cKDTree, vectorised).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.spatial import cKDTree


def block_ids(row: np.ndarray, col: np.ndarray, block_cells: int) -> np.ndarray:
    """Integer block id for each cell: blocks are block_cells x block_cells grid cells."""
    br, bc = np.asarray(row) // block_cells, np.asarray(col) // block_cells
    return br.astype("int64") * 100_000 + bc.astype("int64")


def assign_folds(blocks: np.ndarray, y: np.ndarray, k: int, seed: int) -> dict[int, int]:
    """Block -> fold. Positive-bearing blocks: largest first to the fold with fewest positives (ties: fewest
    blocks, then lowest fold). Remaining blocks: seeded shuffle, each to the fold with fewest cells."""
    ub, inv = np.unique(blocks, return_inverse=True)
    pos = np.bincount(inv, weights=np.asarray(y, dtype=float)).astype(int)
    size = np.bincount(inv)
    fold_pos, fold_blocks, fold_cells = np.zeros(k, int), np.zeros(k, int), np.zeros(k, int)
    out: dict[int, int] = {}
    pos_idx = [i for i in np.argsort(-pos, kind="stable") if pos[i] > 0]
    for i in pos_idx:
        f = min(range(k), key=lambda j: (fold_pos[j], fold_blocks[j], j))
        out[int(ub[i])] = f
        fold_pos[f] += pos[i]
        fold_blocks[f] += 1
        fold_cells[f] += size[i]
    rest = np.array([i for i in range(len(ub)) if pos[i] == 0])
    rng = np.random.default_rng(seed)
    rng.shuffle(rest)
    for i in rest:
        f = int(np.argmin(fold_cells))
        out[int(ub[i])] = f
        fold_cells[f] += size[i]
    return out


def fold_of_cells(blocks: np.ndarray, mapping: dict[int, int]) -> np.ndarray:
    return np.array([mapping[int(b)] for b in blocks], dtype=int)


def within_distance(points_xy: np.ndarray, targets_xy: np.ndarray, dist_m: float) -> np.ndarray:
    """True where a point lies within dist_m (inclusive) of any target point."""
    if len(targets_xy) == 0 or dist_m <= 0:
        return np.zeros(len(points_xy), dtype=bool)
    d, _ = cKDTree(targets_xy).query(points_xy, k=1, distance_upper_bound=dist_m + 1e-6)
    return np.isfinite(d)


@dataclass
class FoldSplit:
    fold: int
    test: np.ndarray  # bool mask over all cells
    train: np.ndarray  # bool mask: not test, not within buffer of test
    buffer_removed: np.ndarray  # bool mask: would be train but dropped by the buffer


def make_splits(fold_id: np.ndarray, xy: np.ndarray, buffer_m: float) -> list[FoldSplit]:
    """One split per fold: test = cells of that fold; train = other cells farther than buffer_m from test."""
    out = []
    for f in np.unique(fold_id):
        test = fold_id == f
        near = np.zeros(len(fold_id), dtype=bool)
        cand = ~test
        near[cand] = within_distance(xy[cand], xy[test], buffer_m)
        out.append(FoldSplit(int(f), test, cand & ~near, near))
    return out


def background_mask(train: np.ndarray, y: np.ndarray, xy: np.ndarray, exclusion_m: float) -> np.ndarray:
    """PU background: unlabelled TRAINING cells farther than exclusion_m from every training positive."""
    pos = train & (y == 1)
    unl = train & (y == 0)
    far = np.zeros(len(y), dtype=bool)
    far[unl] = ~within_distance(xy[unl], xy[pos], exclusion_m)
    return far


def district_split(lon: np.ndarray, split_lon: float) -> np.ndarray:
    """0 = west of split_lon (Tennant Creek district), 1 = east (Cloncurry-Mount Isa district)."""
    return (np.asarray(lon) >= split_lon).astype(int)


def random_folds(n: int, k: int, seed: int) -> np.ndarray:
    """Labelled CONTRAST only: random cell-level folds (no spatial separation)."""
    rng = np.random.default_rng(seed)
    f = np.arange(n) % k
    rng.shuffle(f)
    return f
