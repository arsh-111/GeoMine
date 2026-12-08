"""Exact linear attributions for Model A / Model B (logistic regression pipelines).

decision_function(x) = intercept + sum_j coef_j * z_j, with z = scaler(imputer(x)). So per-feature
contribution coef_j * z_j is exact, relative to the *training-mean cell* (z = 0). Missing-value indicator
columns are attributed to the component of the layer they flag. The served ML score is the regional
percentile of the decision function (monotone), so contributions explain the log-odds ranking value, not
percentile points. Association, not geological causation.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.pipeline import Pipeline

from src.models.baseline import COMPONENTS


def linear_contributions(model: Pipeline, X: np.ndarray, names: list[str]) -> tuple[pd.DataFrame, float]:
    """(per-feature contributions, intercept); contributions.sum(1) + intercept == decision_function."""
    Z = X
    feat_names = list(names)
    for name, step in model.steps[:-1]:
        Z = step.transform(Z)
        if name == "impute" and getattr(step, "indicator_", None) is not None:
            feat_names += [f"missing_{names[i]}" for i in step.indicator_.features_]
    lr = model.steps[-1][1]
    contrib = Z * lr.coef_[0]
    return pd.DataFrame(contrib, columns=feat_names), float(lr.intercept_[0])


def ensemble_integrated_gradients(
    members: list[Pipeline], X: np.ndarray, reference: np.ndarray, names: list[str]
) -> tuple[pd.DataFrame, float]:
    """Integrated gradients of the PU-bagging score F(x) = mean_b f_b(x) from a declared reference cell.

    Each member f_b = LR(scale(impute(x))) is affine in its transformed inputs z_b, so its integrated
    gradient is exactly coef_b * (z_b(x) - z_b(reference)) (missing-value indicator columns included). The
    ensemble attribution is the member average, and by completeness
        contributions.sum(axis=1) + F(reference) == F(x)     (exact, up to float error).
    Members may flag different missing-indicator columns; absent columns count as 0 for that member."""
    ref = np.asarray(reference, dtype="float64").reshape(1, -1)
    total: pd.DataFrame | None = None
    f_ref = 0.0
    for m in members:
        c, _ = linear_contributions(m, X, names)
        cr, _ = linear_contributions(m, ref, names)
        ig = c - cr.to_numpy()
        total = ig if total is None else total.add(ig, fill_value=0.0)
        f_ref += float(m.decision_function(ref)[0])
    n = len(members)
    return total / n, f_ref / n


def to_components(contrib: pd.DataFrame, component_of: dict[str, str]) -> pd.DataFrame:
    """Sum feature contributions per component (indicator 'missing_X' -> component of X)."""
    out = {c: np.zeros(len(contrib)) for c in COMPONENTS}
    for col in contrib.columns:
        base = col.removeprefix("missing_")
        out[component_of[base]] += contrib[col].to_numpy()
    return pd.DataFrame(out)
