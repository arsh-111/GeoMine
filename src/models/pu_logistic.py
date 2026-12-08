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
* PUBAG: PU bagging (notebook Stage 6, Model 2): ``n_estimators`` Model-A-style pipelines, each fitted on all
     training positives + ``unlabelled_ratio`` x as many PU-background rows sampled without replacement.
     Score = mean member decision function (log-odds); disagreement = std across members (not calibrated
     uncertainty). C is fixed (declared in configs/cv.yaml); ``PUBAG_nested`` picks C by inner spatial CV.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field

import numpy as np
from joblib import Parallel, delayed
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


class PUBaggingLR:
    """Bagged logistic regressions for positive-unlabelled data. Unlabelled rows are background, never
    negatives; the output is a ranking value. Members are ``pipeline_a`` (impute + indicators, scale, LR), so
    each member is affine in its transformed inputs and the ensemble mean is exactly attributable."""

    def __init__(self, n_estimators: int = 20, unlabelled_ratio: float = 20, C: float = 1.0, seed: int = 0):
        self.n_estimators, self.unlabelled_ratio, self.C, self.seed = n_estimators, unlabelled_ratio, C, seed
        self.members_: list[Pipeline] = []

    def fit(self, X: np.ndarray, y: np.ndarray) -> PUBaggingLR:
        pos, unl = np.flatnonzero(y == 1), np.flatnonzero(y == 0)
        if not len(pos) or not len(unl):
            raise ValueError("PU bagging needs positive and unlabelled rows")
        rng = np.random.default_rng(self.seed)
        k = min(len(unl), int(round(self.unlabelled_ratio * len(pos))))
        self.members_, self.bags_ = [], []
        for _ in range(self.n_estimators):
            rows = np.concatenate([pos, rng.choice(unl, k, replace=False)])  # indices into the X passed here
            self.bags_.append(rows)
            self.members_.append(pipeline_a(self.C).fit(X[rows], y[rows]))
        return self

    def member_scores(self, X: np.ndarray) -> np.ndarray:
        """(n_estimators, n) member decision functions (log-odds)."""
        return np.stack([m.decision_function(X) for m in self.members_])

    def decision_function(self, X: np.ndarray) -> np.ndarray:
        return self.member_scores(X).mean(axis=0)

    def disagreement(self, X: np.ndarray) -> np.ndarray:
        """Std of member log-odds: ensemble disagreement, NOT calibrated predictive uncertainty."""
        return self.member_scores(X).std(axis=0)


def pubag(cfg: dict, seed: int, C: float | None = None) -> PUBaggingLR:
    p = cfg["pu_bagging"]
    return PUBaggingLR(p["n_estimators"], p["unlabelled_ratio"], p["C"] if C is None else C, seed)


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


def select_C(
    X: np.ndarray, train: np.ndarray, ctx: TrainContext, C_grid, inner_k: int, make=None
) -> tuple[float, dict]:
    """Inner spatial CV over the TRAINING blocks only (same block, buffer and background rules).
    ``make(C)`` builds the estimator (default ``pipeline_a``)."""
    make = make or pipeline_a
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
            m = make(C).fit(X[rows], ctx.y[rows])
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
    if kind == "PUBAG":  # fixed, declared C; bags are drawn from this fold's training rows only
        det.update(C=cfg["pu_bagging"]["C"])
        return pubag(cfg, ctx.seed).fit(X[rows], ctx.y[rows]), det
    if kind == "PUBAG_nested":  # C chosen by inner spatial CV over the training blocks only
        m = cfg["model_a"]

        def make(c):
            return pubag(cfg, ctx.seed, c)

        C, means = select_C(X, train, ctx, m["C_grid"], m["inner_folds"], make=make)
        det.update(C=C, inner_auc=means)
        return pubag(cfg, ctx.seed, C).fit(X[rows], ctx.y[rows]), det
    raise ValueError(kind)


def _fit_and_score(kind: str, X: np.ndarray, sp, ctx: TrainContext, cfg: dict) -> tuple[np.ndarray, dict]:
    """One outer fold: fit on its training mask, score its test cells (runs in a worker process)."""
    model, det = fit_model(kind, X, sp.train, ctx, cfg)
    return score(model, X[sp.test]), det


def cross_validated_scores(
    kind: str, X: np.ndarray, fold_id: np.ndarray, ctx: TrainContext, cfg: dict
) -> tuple[np.ndarray, list[dict]]:
    """Out-of-fold scores for every cell + per-fold details (positives, buffer removals, chosen C).
    The buffer (outer and inner) is ``ctx.buffer_m``; use a different context for sensitivity runs."""
    oof = np.full(len(ctx.y), np.nan)
    details = []
    splits = list(make_splits(fold_id, ctx.xy, ctx.buffer_m))
    # Folds are independent (own training rows, own seeded RNG), so fit them in parallel processes, one per
    # fold. Workers get fewer BLAS threads, which changes float summation order: out-of-fold scores move by
    # <= 3e-7 and every reported metric is unchanged (reports/final_optimization_and_cleanup.md).
    n_jobs = min(len(splits), os.cpu_count() or 1)
    fitted = Parallel(n_jobs=n_jobs)(delayed(_fit_and_score)(kind, X, sp, ctx, cfg) for sp in splits)
    for sp, (test_scores, det) in zip(splits, fitted, strict=True):
        oof[sp.test] = test_scores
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
