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


def to_components(contrib: pd.DataFrame, component_of: dict[str, str]) -> pd.DataFrame:
    """Sum feature contributions per component (indicator 'missing_X' -> component of X)."""
    out = {c: np.zeros(len(contrib)) for c in COMPONENTS}
    for col in contrib.columns:
        base = col.removeprefix("missing_")
        out[component_of[base]] += contrib[col].to_numpy()
    return pd.DataFrame(out)
