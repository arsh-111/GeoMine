"""Explanation tests: exact decompositions, saturation rule, drivers, ML attributions (CLAUDE.md §12)."""

from __future__ import annotations

import copy
import json

import numpy as np
import pandas as pd
import pytest

from src.explanations.baseline_attrib import component_deductions, component_gains, floor_score, layer_points
from src.explanations.drivers import layer_catalogue, one_line_reason, top_drivers
from src.explanations.ml_attrib import linear_contributions, to_components
from src.features.build_features import feature_column
from src.features.layer_audit import feature_entries
from src.models.baseline import COMPONENTS, compute_baseline
from src.models.pu_logistic import pipeline_a, pipeline_b
from src.utils.config import REPO_ROOT, load_yaml


@pytest.fixture
def cfg():
    return copy.deepcopy(load_yaml("features"))


def toy(cfg, n, rng, density=0.4):
    cols = [feature_column(e) for e in feature_entries(cfg)]
    df = pd.DataFrame({c: rng.uniform(0, 1, n) * (rng.uniform(size=n) < density) for c in cols})
    df.loc[: n // 10, "D3"] = np.nan  # some missing values
    df.insert(0, "cell_id", [f"c_0_{i}" for i in range(n)])
    return df


def test_decompositions_are_exact(cfg):
    rng = np.random.default_rng(0)
    f = toy(cfg, 400, rng)
    f.loc[5, [feature_column(e) for e in feature_entries(cfg)]] = 1.0  # a score-100 cell
    f.loc[6, [feature_column(e) for e in feature_entries(cfg)]] = 0.0  # a floor cell
    b = compute_baseline(f, cfg)
    s = b.score.to_numpy()
    assert np.allclose(component_deductions(b).sum(axis=1), 100 - s, atol=1e-9)
    assert np.allclose(component_gains(b, cfg).sum(axis=1), s - floor_score(cfg), atol=1e-9)
    pts = layer_points(f, b, cfg)
    assert np.allclose(pts.sum(axis=1), s - floor_score(cfg), atol=1e-9)
    assert (pts.to_numpy() >= -1e-12).all()
    assert floor_score(cfg) == pytest.approx(100 * cfg["baseline"]["epsilon"])
    assert pts.iloc[6].abs().max() == 0 and component_deductions(b).iloc[5].abs().max() == 0


def test_layer_points_stay_in_their_component_and_go_to_argmax(cfg):
    f = toy(cfg, 1, np.random.default_rng(1), density=0)
    f["S3a"], f["S3b"] = 0.2, 0.6  # criterion S3 = max -> S3b
    f["P1"] = 0.5
    b = compute_baseline(f, cfg)
    pts = layer_points(f, b, cfg).iloc[0]
    assert pts["S3a"] == 0 and pts["S3b"] > 0 and pts["P1"] > 0
    gains = component_gains(b, cfg).iloc[0]
    assert pts["S3b"] == pytest.approx(gains["gain_source"]) and pts["P1"] == pytest.approx(
        gains["gain_pathway"]
    )


def test_saturated_criteria_share_equally(cfg):
    f = toy(cfg, 1, np.random.default_rng(2), density=0)
    f["S2"], f["S5"], f["S1b"] = 1.0, 1.0, 0.4  # two saturated source criteria
    b = compute_baseline(f, cfg)
    pts = layer_points(f, b, cfg).iloc[0]
    assert pts["S2"] == pytest.approx(pts["S5"]) and pts["S1b"] == 0
    assert pts["S2"] + pts["S5"] == pytest.approx(component_gains(b, cfg).iloc[0]["gain_source"])


def test_drivers_sorted_tagged_and_plain(cfg):
    f = toy(cfg, 50, np.random.default_rng(3))
    b = compute_baseline(f, cfg)
    pts, ded = layer_points(f, b, cfg), component_deductions(b)
    cat = layer_catalogue(cfg)
    for i in range(50):
        row = {
            **{f"pts_{k}": v for k, v in pts.iloc[i].items()},
            **ded.iloc[i].to_dict(),
            **{f"comp_{c}": b.iloc[i][f"comp_{c}"] for c in COMPONENTS},
        }
        d = top_drivers(row, cat, cfg["baseline"]["epsilon"], 3)
        assert len(d) <= 3 and [abs(x.points) for x in d] == sorted((abs(x.points) for x in d), reverse=True)
        for x in d:
            assert x.component == (cat[x.name]["component"] if x.kind == "layer" else x.name)
            assert x.component in x.text and "probab" not in x.text.lower()
        assert isinstance(one_line_reason(d), str)


def test_ml_attributions_sum_to_log_odds(cfg):
    rng = np.random.default_rng(4)
    X = rng.normal(size=(300, 4))
    X[rng.uniform(size=300) < 0.1, 1] = np.nan
    y = (rng.uniform(size=300) < 0.2).astype(int)
    names = ["S2", "D3", "P1", "T2"]
    m = pipeline_a(1.0).fit(X, y)
    contrib, b0 = linear_contributions(m, X, names)
    assert "missing_D3" in contrib.columns
    assert np.allclose(contrib.sum(axis=1) + b0, m.decision_function(X), atol=1e-9)
    comp = to_components(contrib, {"S2": "source", "D3": "energy", "P1": "pathway", "T2": "deposition"})
    assert np.allclose(comp["energy"], contrib["D3"] + contrib["missing_D3"])
    mb = pipeline_b(1.0).fit(np.nan_to_num(X), y)
    cb, ib = linear_contributions(mb, np.nan_to_num(X), list(COMPONENTS))
    assert np.allclose(cb.sum(axis=1) + ib, mb.decision_function(np.nan_to_num(X)), atol=1e-9)


TABLE = REPO_ROOT / "data/outputs/cell_table.parquet"


@pytest.mark.skipif(not TABLE.exists(), reason="cell table not built")
def test_real_cell_table_identities():
    t = pd.read_parquet(TABLE)
    man = json.loads((REPO_ROOT / "data/outputs/manifest.json").read_text(encoding="utf-8"))
    assert max(man["identity_max_error"].values()) < 1e-9
    pts = t.filter(like="pts_").sum(axis=1).to_numpy("float64")
    assert np.allclose(pts, t.score - man["floor_score"], atol=1e-3)  # float32 storage
    ded = t[[f"ded_{c}" for c in COMPONENTS]].sum(axis=1)
    assert np.allclose(ded, 100 - t.score, atol=1e-9)
    # served score == baseline recomputed from the feature table alone (no GA / label input can leak in)
    feats = pd.read_parquet(REPO_ROOT / "data/processed/features.parquet")
    recomputed = compute_baseline(feats, load_yaml("features"))
    assert np.allclose(recomputed.score.to_numpy(), t.score.to_numpy(), atol=1e-9)
