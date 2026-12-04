"""PU-style data-driven models (CLAUDE.md §7, rules 4 and 7).

Training data per fold = positives in training blocks vs ALL unlabelled training cells farther than
``exclusion_m`` from any training positive (background, never "negatives"), class_weight='balanced'.
Everything fitted (imputer, scaler, C selection) sees only the rows passed to ``fit_*`` - i.e. one fold's
training rows. The returned score is the decision function (log-odds scale), used only as a RANKING.

Models
* A: median-impute (+ missing indicators) -> standardise -> L2 logistic regression on the 30 ML features;
     C chosen by inner spatial CV over the training blocks only.
* B: standardise -> logistic regression on log(baseline component scores) (4 inputs): a learned-weight
     version of the label-free baseline.
* GBDT (conditional): depth-2 HistGradientBoosting with +1 monotonic constraints.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from src.models.evaluate import auc
from src.models.spatial_cv import assign_folds, background_mask, make_splits, within_distance

log = logging.getLogger(__name__)


def pipeline_a(C: float) -> Pipeline:
    return Pipeline(
        [
            ("impute", SimpleImputer(strategy="median", add_indicator=True)),
            ("scale", StandardScaler()),
            ("lr", LogisticRegression(C=C, class_weight="balanced", max_iter=5000)),
        ]
    )


def pipeline_b(C: float) -> Pipeline:
    return Pipeline(
        [("scale", StandardScaler()), ("lr", LogisticRegression(C=C, class_weight="balanced", max_iter=5000))]
    )


def gbdt(cfg: dict, n_features: int, seed: int) -> HistGradientBoostingClassifier:
    return HistGradientBoostingClassifier(
        max_depth=cfg["max_depth"],
        learning_rate=cfg["learning_rate"],
        max_iter=cfg["max_iter"],
        l2_regularization=cfg["l2_regularization"],
        min_samples_leaf=cfg["min_samples_leaf"],
        monotonic_cst=[1] * n_features,
        class_weight="balanced",
        random_state=seed,
        early_stopping=False,
    )


def score(model, X: np.ndarray) -> np.ndarray:
    """Ranking score: log-odds for LR pipelines, predicted log-odds for GBDT."""
    return model.decision_function(X)


@dataclass
class TrainContext:
    """Cell-level arrays shared by all folds (positions in the full valid-cell table)."""

    y: np.ndarray
    xy: np.ndarray
    blocks: np.ndarray
    exclusion_m: float
    buffer_m: float
    seed: int
    info: dict = field(default_factory=dict)


def training_rows(train: np.ndarray, ctx: TrainContext) -> np.ndarray:
    """Indices used to fit: training positives + PU background (unlabelled, far from training positives)."""
    bg = background_mask(train, ctx.y, ctx.xy, ctx.exclusion_m)
    return np.flatnonzero((train & (ctx.y == 1)) | bg)


def select_C(X: np.ndarray, train: np.ndarray, ctx: TrainContext, C_grid, inner_k: int) -> tuple[float, dict]:
    """Inner spatial CV over the TRAINING blocks only (same block, buffer and background rules)."""
    idx = np.flatnonzero(train)
    mapping = assign_folds(ctx.blocks[idx], ctx.y[idx], inner_k, ctx.seed + 1)
    inner_fold = np.full(len(ctx.y), -1)
    inner_fold[idx] = [mapping[int(b)] for b in ctx.blocks[idx]]
    results = {C: [] for C in C_grid}
    for f in range(inner_k):
        test = inner_fold == f
        if ctx.y[test].sum() == 0:
            continue
        near = np.zeros(len(ctx.y), dtype=bool)
        others = train & ~test
        near[others] = within_distance(ctx.xy[others], ctx.xy[test], ctx.buffer_m)
        inner_train = others & ~near
        rows = training_rows(inner_train, ctx)
        if ctx.y[rows].sum() == 0:
            continue
        for C in C_grid:
            m = pipeline_a(C).fit(X[rows], ctx.y[rows])
            results[C].append(auc(score(m, X[test]), ctx.y[test]))
    means = {C: (float(np.mean(v)) if v else -np.inf) for C, v in results.items()}
    best = max(C_grid, key=lambda C: (means[C], -C))  # ties -> stronger regularisation
    return best, means


def fit_model(kind: str, X: np.ndarray, train: np.ndarray, ctx: TrainContext, cfg: dict):
    """Fit one model on one fold's training mask. Returns (fitted model, details)."""
    rows = training_rows(train, ctx)
    det = {"n_train_pos": int(ctx.y[rows].sum()), "n_background": int((ctx.y[rows] == 0).sum())}
    if kind == "A":
        C, means = select_C(X, train, ctx, cfg["model_a"]["C_grid"], cfg["model_a"]["inner_folds"])
        det.update(C=C, inner_auc=means)
        return pipeline_a(C).fit(X[rows], ctx.y[rows]), det
    if kind == "B":
        det.update(C=cfg["model_b"]["C"])
        return pipeline_b(cfg["model_b"]["C"]).fit(X[rows], ctx.y[rows]), det
    if kind == "GBDT":
        return gbdt(cfg["gbdt"], X.shape[1], ctx.seed).fit(X[rows], ctx.y[rows]), det
    raise ValueError(kind)


def cross_validated_scores(
    kind: str, X: np.ndarray, fold_id: np.ndarray, ctx: TrainContext, cfg: dict
) -> tuple[np.ndarray, list[dict]]:
    """Out-of-fold scores for every cell + per-fold details (positives, buffer removals, chosen C).
    The buffer (outer and inner) is ``ctx.buffer_m``; use a different context for sensitivity runs."""
    oof = np.full(len(ctx.y), np.nan)
    details = []
    for sp in make_splits(fold_id, ctx.xy, ctx.buffer_m):
        model, det = fit_model(kind, X, sp.train, ctx, cfg)
        oof[sp.test] = score(model, X[sp.test])
        det.update(
            fold=sp.fold,
            n_test=int(sp.test.sum()),
            n_test_pos=int(ctx.y[sp.test].sum()),
            buffer_removed_cells=int(sp.buffer_removed.sum()),
            buffer_removed_pos=int((sp.buffer_removed & (ctx.y == 1)).sum()),
        )
        details.append(det)
        log.info("model %s fold %d: %s", kind, sp.fold, {k: v for k, v in det.items() if k != "inner_auc"})
    return oof, details
