"""Leakage tests for model training (rule 4): everything fitted sees only one fold's training rows."""

from __future__ import annotations

import numpy as np
import pytest

from src.features.build_features import ml_feature_columns
from src.models import pu_logistic
from src.models.pu_logistic import TrainContext, cross_validated_scores, fit_model, training_rows
from src.models.spatial_cv import assign_folds, block_ids, fold_of_cells, make_splits
from src.utils.config import load_yaml

CV = load_yaml("cv")


@pytest.fixture
def toy():
    rng = np.random.default_rng(0)
    n = 40
    r, c = np.meshgrid(np.arange(n), np.arange(n), indexing="ij")
    r, c = r.ravel(), c.ravel()
    xy = np.column_stack([c * 2000.0, -r * 2000.0])
    X = rng.normal(size=(len(r), 4))
    X[rng.uniform(size=len(r)) < 0.05, 1] = np.nan  # some missing values to impute
    X[c >= 30, 0] += 50.0  # a region with very different scale
    logit = 2 * np.nan_to_num(X[:, 2]) - 6
    y = (rng.uniform(size=len(r)) < 1 / (1 + np.exp(-logit))).astype(int)
    blocks = block_ids(r, c, 10)
    ctx = TrainContext(y=y, xy=xy, blocks=blocks, exclusion_m=4000, buffer_m=4000, seed=0)
    fold = fold_of_cells(blocks, assign_folds(blocks, y, 3, seed=0))
    cfg = {"model_a": {"C_grid": [0.01, 1.0], "inner_folds": 2}, "model_b": {"C": 1.0}, "gbdt": CV["gbdt"]}
    return X, y, ctx, fold, cfg


def test_imputer_and_scaler_fitted_on_training_rows_only(toy):
    X, y, ctx, fold, cfg = toy
    sp = make_splits(fold, ctx.xy, ctx.buffer_m)[0]
    model, _ = fit_model("A", X, sp.train, ctx, cfg)
    rows = training_rows(sp.train, ctx)
    assert not np.isin(rows, np.flatnonzero(sp.test)).any()
    imp = model.named_steps["impute"]
    assert np.allclose(imp.statistics_, np.nanmedian(X[rows], axis=0))
    Xi = imp.transform(X[rows])
    assert np.allclose(model.named_steps["scale"].mean_, Xi.mean(axis=0))
    # and NOT the all-data statistics (the test fold contains the high-offset region for some fold)
    assert not np.allclose(imp.statistics_, np.nanmedian(X, axis=0)) or sp.test.sum() == 0


def test_inner_cv_never_sees_outer_test_rows(toy, monkeypatch):
    X, y, ctx, fold, cfg = toy
    seen = []
    real = pu_logistic.pipeline_a

    def spy(C):
        p = real(C)
        orig_fit = p.fit

        def fit(Xf, yf):
            seen.append(Xf.copy())
            return orig_fit(Xf, yf)

        p.fit = fit
        return p

    monkeypatch.setattr(pu_logistic, "pipeline_a", spy)
    sp = make_splits(fold, ctx.xy, ctx.buffer_m)[1]
    fit_model("A", X, sp.train, ctx, cfg)
    test_rows = {tuple(np.nan_to_num(v, nan=-999)) for v in X[sp.test]}
    for Xf in seen:
        assert not ({tuple(np.nan_to_num(v, nan=-999)) for v in Xf} & test_rows)
    assert len(seen) >= 2  # inner fits + final fit happened


def test_oof_scores_cover_every_cell_once(toy):
    X, y, ctx, fold, cfg = toy
    for kind in ("A", "B", "GBDT"):
        Xk = np.nan_to_num(X) if kind == "B" else X
        oof, det = cross_validated_scores(kind, Xk, fold, ctx, cfg)
        assert np.isfinite(oof).all()
        assert sum(d["n_test"] for d in det) == len(y)


def test_ga_columns_never_in_ml_features():
    cols = ml_feature_columns(load_yaml("features"))
    assert not [c for c in cols if c.lower().startswith(("ga_", "iocg_"))]
