"""PU bagging, ensemble explanation and the model-selection rule (docs/model_selection_protocol.md).

Synthetic data only (no mocks of the model): checks leakage boundaries, reproducibility, ensemble maths,
serialization, exact integrated-gradients reconstruction and the mechanical selection rule.
"""

from __future__ import annotations

import io

import joblib
import numpy as np
import pytest

from src.explanations.ml_attrib import ensemble_integrated_gradients
from src.models import pu_logistic
from src.models.evaluate import auc
from src.models.pu_logistic import (
    PUBaggingLR,
    TrainContext,
    cross_validated_scores,
    fit_model,
    training_rows,
)
from src.models.selection import (
    bootstrap_mean_fold_auc,
    mean_fold_auc,
    per_positive_fold_u,
    select_model,
)
from src.models.spatial_cv import assign_folds, background_mask, block_ids, fold_of_cells, make_splits
from src.utils.config import load_yaml

CV = load_yaml("cv")


@pytest.fixture
def toy():
    rng = np.random.default_rng(1)
    n = 40
    r, c = np.meshgrid(np.arange(n), np.arange(n), indexing="ij")
    r, c = r.ravel(), c.ravel()
    xy = np.column_stack([c * 2000.0, -r * 2000.0])
    X = rng.normal(size=(len(r), 4))
    X[rng.uniform(size=len(r)) < 0.05, 1] = np.nan
    logit = 2 * np.nan_to_num(X[:, 2]) - 6
    y = (rng.uniform(size=len(r)) < 1 / (1 + np.exp(-logit))).astype(int)
    blocks = block_ids(r, c, 10)
    ctx = TrainContext(y=y, xy=xy, blocks=blocks, exclusion_m=4000, buffer_m=4000, seed=0)
    fold = fold_of_cells(blocks, assign_folds(blocks, y, 3, seed=0))
    cfg = {
        "model_a": {"C_grid": [0.01, 1.0], "inner_folds": 2},
        "model_b": {"C": 1.0},
        "gbdt": CV["gbdt"],
        "pu_bagging": {"n_estimators": 5, "unlabelled_ratio": 4, "C": 1.0},
    }
    return X, y, ctx, fold, cfg


def test_declared_config_matches_notebook_reference():
    p = CV["pu_bagging"]
    assert (p["n_estimators"], p["unlabelled_ratio"], p["C"]) == (20, 20, 1.0)
    assert CV["blocks"]["size_m"] >= 50_000


def test_members_see_only_training_fold_pu_background(toy, monkeypatch):
    """Every member fits on training positives + background rows of THIS fold (no test, no near-positive)."""
    X, y, ctx, fold, cfg = toy
    sp = make_splits(fold, ctx.xy, ctx.buffer_m)[0]
    seen = []
    real = pu_logistic.pipeline_a

    def spy(C):
        p = real(C)
        f0 = p.fit
        p.fit = lambda Xf, yf: (seen.append(Xf.copy()), f0(Xf, yf))[1]
        return p

    monkeypatch.setattr(pu_logistic, "pipeline_a", spy)
    model, det = fit_model("PUBAG", X, sp.train, ctx, cfg)
    allowed = training_rows(sp.train, ctx)
    key = lambda a: {tuple(np.nan_to_num(v, nan=-999)) for v in a}  # noqa: E731
    ok_rows = key(X[allowed])
    bad_rows = key(X[sp.test]) | key(X[sp.train & (y == 0) & ~background_mask(sp.train, y, ctx.xy, 4000)])
    assert len(seen) == cfg["pu_bagging"]["n_estimators"]
    for Xf in seen:
        rows = key(Xf)
        assert rows <= ok_rows and not (rows & bad_rows)
    assert det["C"] == 1.0


def test_bags_sizes_and_sampling_without_replacement(toy):
    X, y, *_ = toy
    m = PUBaggingLR(n_estimators=6, unlabelled_ratio=3, C=1.0, seed=7).fit(np.nan_to_num(X), y)
    n_pos = int(y.sum())
    for rows in m.bags_:
        assert len(rows) == n_pos + 3 * n_pos
        unl = rows[y[rows] == 0]
        assert len(unl) == len(set(unl.tolist())) == 3 * n_pos
        assert set(np.flatnonzero(y == 1)) <= set(rows.tolist())


def test_reproducible_and_seed_dependent(toy):
    X, y, *_ = toy
    a = PUBaggingLR(5, 4, 1.0, seed=3).fit(X, y).decision_function(X)
    b = PUBaggingLR(5, 4, 1.0, seed=3).fit(X, y).decision_function(X)
    c = PUBaggingLR(5, 4, 1.0, seed=4).fit(X, y).decision_function(X)
    assert np.array_equal(a, b) and not np.allclose(a, c)


def test_ensemble_mean_and_disagreement(toy):
    X, y, *_ = toy
    m = PUBaggingLR(5, 4, 1.0, seed=0).fit(X, y)
    members = np.stack([p.decision_function(X) for p in m.members_])
    assert np.allclose(m.decision_function(X), members.mean(axis=0))
    assert np.allclose(m.disagreement(X), members.std(axis=0))


def test_serialization_round_trip(toy):
    X, y, *_ = toy
    m = PUBaggingLR(5, 4, 1.0, seed=0).fit(X, y)
    buf = io.BytesIO()
    joblib.dump(m, buf)
    buf.seek(0)
    assert np.array_equal(joblib.load(buf).decision_function(X), m.decision_function(X))


def test_integrated_gradients_reconstruct_ensemble_score(toy):
    """sum(contributions) + F(reference) == F(x) exactly, including rows with missing values and members
    whose missing-indicator columns differ."""
    X, y, *_ = toy
    m = PUBaggingLR(8, 4, 1.0, seed=2).fit(X, y)
    ref = np.nanmedian(X, axis=0)
    contrib, f_ref = ensemble_integrated_gradients(m.members_, X, ref, ["a", "b", "c", "d"])
    assert np.allclose(contrib.sum(axis=1) + f_ref, m.decision_function(X), atol=1e-9)
    assert np.isnan(X).any()  # the toy really contains missing values
    # the reference cell itself has zero attribution
    c0, _ = ensemble_integrated_gradients(m.members_, ref[None, :], ref, ["a", "b", "c", "d"])
    assert np.allclose(c0.to_numpy(), 0.0)


def test_cv_covers_every_cell_for_pu_kinds(toy):
    X, y, ctx, fold, cfg = toy
    for kind in ("PUBAG", "PUBAG_nested"):
        oof, det = cross_validated_scores(kind, X, fold, ctx, cfg)
        assert np.isfinite(oof).all() and sum(d["n_test"] for d in det) == len(y)
        if kind == "PUBAG_nested":
            assert all(d["C"] in cfg["model_a"]["C_grid"] for d in det)


def test_per_positive_u_matches_fold_auc():
    rng = np.random.default_rng(0)
    n = 600
    y = (rng.uniform(size=n) < 0.05).astype(int)
    s = rng.normal(size=n) + 2 * y
    fold = rng.integers(0, 3, n)
    u = per_positive_fold_u(s, fold, y)
    pos_fold = fold[y == 1]
    expected = np.mean([auc(s[fold == f], y[fold == f]) for f in np.unique(fold) if y[fold == f].any()])
    assert mean_fold_auc(u, pos_fold) == pytest.approx(expected)


def _summary(mfa, cap=0.72, worst=0.8):
    return {
        "mean_fold_auc": mfa,
        "capture@10": cap,
        "worst_fold_auc": worst,
        "n_pos": 25,
        "n_pos_expected": 25,
        "train_s": 10.0,
        "peak_rss_mb": 900.0,
    }


def test_selection_rule_retains_incumbent_on_small_or_uncertain_gain():
    scfg = CV["selection"]
    draws = {
        "baseline": np.full(200, 0.90),
        "model_A": np.full(200, 0.905),
        "model_B": np.full(200, 0.99),
        "model_PUBAG": np.linspace(0.85, 0.99, 200),
    }
    summ = {
        "baseline": _summary(0.90),
        "model_A": _summary(0.905),
        "model_B": _summary(0.99),
        "model_PUBAG": _summary(0.92),
    }
    out = select_model(summ, draws, scfg)
    assert out["selected"] == "baseline" and not out["changed"]
    assert not out["candidates"]["model_A"]["checks"]["min_improvement"]  # +0.005 < 0.02
    assert not out["candidates"]["model_B"]["checks"]["layer_level_attribution"]  # component-level only
    assert not out["candidates"]["model_PUBAG"]["checks"]["ci_lower_above_zero"]  # CI spans 0


def test_selection_rule_switches_and_tie_breaks_to_simpler_model():
    scfg = CV["selection"]
    draws = {
        "baseline": np.full(200, 0.80),
        "model_A": np.full(200, 0.90),
        "model_B": np.full(200, 0.80),
        "model_PUBAG": np.full(200, 0.91),
    }
    summ = {
        "baseline": _summary(0.80),
        "model_A": _summary(0.90),
        "model_B": _summary(0.80),
        "model_PUBAG": _summary(0.91),
    }
    out = select_model(summ, draws, scfg)
    assert out["selected"] == "model_A" and out["changed"]  # PU is best but within 0.02 -> simpler wins
    summ["model_A"] = _summary(0.90, cap=0.60)  # capture@10 guard: -0.12 > one positive
    assert select_model(summ, draws, scfg)["selected"] == "model_PUBAG"


def test_bootstrap_draws_are_paired():
    u = {"a": np.array([0.1, 0.2, 0.3, 0.4]), "b": np.array([0.1, 0.2, 0.3, 0.4])}
    d = bootstrap_mean_fold_auc(u, np.array([0, 0, 1, 1]), np.array([5, 6, 7, 8]), 50, 0)
    assert np.array_equal(d["a"], d["b"])  # identical inputs + same resamples -> identical draws
