"""Metric tests on hand-built toy cases with known answers (CLAUDE.md §12)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.models.evaluate import (
    auc,
    block_bootstrap,
    capture_at,
    paired_differences,
    positive_ranks,
    success_curve,
    within_group_percentile,
)


def test_perfect_ranking():
    s = np.arange(100, 0, -1.0)  # cell 0 highest
    y = np.zeros(100)
    y[:5] = 1  # positives are the top 5 % of area
    assert capture_at(s, y, 0.05) == pytest.approx(1.0)
    assert capture_at(s, y, 0.02) == pytest.approx(0.4)
    assert auc(s, y) == pytest.approx(1.0)


def test_worst_ranking():
    s = np.arange(100, 0, -1.0)
    y = np.zeros(100)
    y[-5:] = 1
    assert capture_at(s, y, 0.20) == 0.0
    assert auc(s, y) == pytest.approx(0.0)


def test_known_auc_matches_mann_whitney():
    rng = np.random.default_rng(0)
    s = rng.normal(size=300)
    y = (rng.uniform(size=300) < 0.1).astype(int)
    pos, unl = s[y == 1], s[y == 0]
    expected = np.mean([(p > u) + 0.5 * (p == u) for p in pos for u in unl])
    assert auc(s, y) == pytest.approx(expected)


def test_ties_use_expected_value_under_random_order():
    # 10 cells all tied, 2 positives: top 10 % area should capture 10 % of positives in expectation.
    s = np.ones(10)
    y = np.zeros(10)
    y[[3, 7]] = 1
    assert capture_at(s, y, 0.10) == pytest.approx(0.10)
    assert capture_at(s, y, 0.50) == pytest.approx(0.50)
    assert auc(s, y) == pytest.approx(0.5)


def test_success_curve_endpoints_and_monotone():
    rng = np.random.default_rng(1)
    s = rng.normal(size=500)
    y = (rng.uniform(size=500) < 0.05).astype(int)
    xs, cs = success_curve(s, y)
    assert cs[0] == 0.0 and cs[-1] == pytest.approx(1.0)
    assert np.all(np.diff(cs) >= -1e-12)


def test_nan_scores_rejected():
    with pytest.raises(ValueError):
        positive_ranks(np.array([1.0, np.nan]), np.array([1, 0]))


def test_within_group_percentile():
    p = within_group_percentile(np.array([1.0, 2.0, 100.0, 200.0]), np.array([0, 0, 1, 1]))
    assert list(p) == [0.5, 1.0, 0.5, 1.0]  # scale differences between folds disappear


def test_block_bootstrap_and_paired_difference():
    s_good = np.arange(100, 0, -1.0)
    y = np.zeros(100)
    y[[0, 1, 2, 50, 51]] = 1
    s_bad = -s_good
    ranks = {"good": positive_ranks(s_good, y), "bad": positive_ranks(s_bad, y)}
    blocks = np.array([0, 0, 0, 1, 1])
    boot = block_bootstrap(ranks, blocks, [0.1], reps=200, seed=0)
    assert set(boot.method) == {"good", "bad"}
    lo = boot.query("method == 'good' and metric == 'capture@10'").lo.iloc[0]
    assert 0.0 <= lo <= 1.0
    point = {m: {"auc": 1 - r.u.mean(), "capture@10": float((r.lo < 0.1).mean())} for m, r in ranks.items()}
    diff = paired_differences(boot, [("good", "bad")], point)
    d = diff.query("metric == 'auc'").iloc[0]
    assert d.lo > 0 and d.estimate > 0  # good is better under every resample
    assert isinstance(diff, pd.DataFrame)
