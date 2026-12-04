"""Baseline tests: hand-computed toy cases, exact decomposition, monotonicity, label-free guarantees."""

from __future__ import annotations

import copy
import inspect
import math

import numpy as np
import pandas as pd
import pytest

from src.features.build_features import feature_column
from src.features.layer_audit import feature_entries
from src.models.baseline import COMPONENTS, compute_baseline, criterion_map, criterion_of, fuzzy_or
from src.utils.config import REPO_ROOT, load_yaml


@pytest.fixture
def cfg():
    return copy.deepcopy(load_yaml("features"))


def toy(cfg, n=1, value=0.0, **overrides):
    cols = [feature_column(e) for e in feature_entries(cfg)]
    df = pd.DataFrame({c: np.full(n, value, dtype="float64") for c in cols})
    for k, v in overrides.items():
        df[k] = v
    df.insert(0, "cell_id", [f"c_0_{i}" for i in range(n)])
    return df


def test_criterion_codes():
    assert [criterion_of(c) for c in ["S3a", "T1c1", "D3", "P2b", "T1a"]] == ["S3", "T1", "D3", "P2", "T1"]
    with pytest.raises(ValueError):
        criterion_of("X1")


def test_criteria_never_span_components(cfg):
    m = criterion_map(cfg)
    assert set(d["component"] for d in m.values()) == set(COMPONENTS)
    cfg["components"]["energy"]["features"].append({"layer": "x", "ga_criterion": "S9z", "kind": "binary"})
    cfg["components"]["source"]["features"].append({"layer": "y", "ga_criterion": "S9a", "kind": "binary"})
    with pytest.raises(ValueError, match="spans components"):
        criterion_map(cfg)


def test_fuzzy_or_hand_values():
    assert fuzzy_or(np.array([[0.5, 0.5]]))[0] == pytest.approx(0.75)
    assert fuzzy_or(np.array([[0.0, 0.0]]))[0] == 0.0
    assert fuzzy_or(np.array([[np.nan, 0.4]]))[0] == pytest.approx(0.4)  # missing = no evidence
    assert fuzzy_or(np.array([[1.0, 0.3]]))[0] == 1.0


def test_all_zero_cell_scores_epsilon(cfg):
    r = compute_baseline(toy(cfg), cfg).iloc[0]
    eps = cfg["baseline"]["epsilon"]
    assert all(r[f"comp_{c}"] == eps for c in COMPONENTS)
    assert r["score"] == pytest.approx(100 * eps)


def test_hand_computed_score(cfg):
    # one criterion per component: source S2=0.5, energy D3=0.8, pathway P1=0.2, deposition T2=1.0
    df = toy(cfg, S2=0.5, D3=0.8, P1=0.2, T2=1.0)
    r = compute_baseline(df, cfg).iloc[0]
    assert [r[f"comp_{c}"] for c in COMPONENTS] == pytest.approx([0.5, 0.8, 0.2, 1.0])
    assert r["score"] == pytest.approx(100 * (0.5 * 0.8 * 0.2 * 1.0) ** 0.25)


def test_subclasses_use_max_not_sum(cfg):
    df = toy(cfg, S3a=0.2, S3b=0.6)
    r = compute_baseline(df, cfg).iloc[0]
    assert r["crit_S3"] == pytest.approx(0.6)
    assert r["comp_source"] == pytest.approx(0.6)  # not 1-(0.8*0.4)=0.68


def test_s4_and_t1a_both_count_in_baseline(cfg):
    df = toy(cfg, S4=0.5, T1a=0.5)
    r = compute_baseline(df, cfg).iloc[0]
    assert r["comp_source"] == pytest.approx(0.5) and r["comp_deposition"] == pytest.approx(0.5)


def test_unequal_weights(cfg):
    cfg["baseline"]["weights"] = {"source": 2.0, "energy": 1.0, "pathway": 1.0, "deposition": 1.0}
    r = compute_baseline(toy(cfg, S2=0.5, D3=0.8, P1=0.2, T2=1.0), cfg).iloc[0]
    assert r["score"] == pytest.approx(100 * 0.5**0.4 * 0.8**0.2 * 0.2**0.2 * 1.0**0.2)
    cfg["baseline"]["weights"]["energy"] = 0.0
    with pytest.raises(ValueError):
        compute_baseline(toy(cfg), cfg)


def test_exact_log_decomposition_and_shares(cfg):
    rng = np.random.default_rng(0)
    cols = [feature_column(e) for e in feature_entries(cfg)]
    df = toy(cfg, n=500, **{c: rng.uniform(0, 1, 500) * (rng.uniform(size=500) < 0.3) for c in cols})
    res = compute_baseline(df, cfg)
    logs = res[[f"logcontrib_{c}" for c in COMPONENTS]].sum(axis=1)
    assert np.max(np.abs(logs - np.log(res["score"] / 100))) < 1e-12
    shares = res[[f"deduction_share_{c}" for c in COMPONENTS]].sum(axis=1)
    assert np.allclose(shares[res.score < 100], 1.0)
    assert (res[[f"logcontrib_{c}" for c in COMPONENTS]] <= 1e-15).all().all()


def test_component_internal_decomposition_is_exact(cfg):
    rng = np.random.default_rng(1)
    df = toy(
        cfg, n=200, S2=rng.uniform(0, 0.9, 200), S5=rng.uniform(0, 0.9, 200), S6=rng.uniform(0, 0.9, 200)
    )
    res = compute_baseline(df, cfg)
    ks = [k for k, d in criterion_map(cfg).items() if d["component"] == "source"]
    lhs = np.log(1 - res["raw_source"])
    rhs = np.log(1 - res[[f"crit_{k}" for k in ks]].fillna(0)).sum(axis=1)
    assert np.max(np.abs(lhs - rhs)) < 1e-12


def test_monotone_in_every_feature(cfg):
    rng = np.random.default_rng(2)
    cols = [feature_column(e) for e in feature_entries(cfg)]
    base = toy(cfg, n=50, **{c: rng.uniform(0, 0.8, 50) for c in cols})
    s0 = compute_baseline(base, cfg)["score"]
    for c in cols:
        up = base.copy()
        up[c] = np.minimum(up[c] + 0.2, 1.0)
        assert (compute_baseline(up, cfg)["score"] >= s0 - 1e-12).all(), c


def test_percentile_semantics(cfg):
    df = toy(cfg, n=4, S2=[0.1, 0.5, 0.5, 0.9], D3=0.5, P1=0.5, T2=0.5)
    p = compute_baseline(df, cfg)["percentile"].tolist()
    assert p == [25.0, 75.0, 75.0, 100.0]  # % of cells scoring <= this cell (ties share)


def test_missing_layer_counts_as_no_evidence(cfg):
    a = compute_baseline(toy(cfg, D3=np.nan, D2a=0.4), cfg).iloc[0]
    assert math.isnan(a["crit_D3"]) and a["comp_energy"] == pytest.approx(0.4)


def test_baseline_is_label_free_by_construction(cfg):
    assert list(inspect.signature(compute_baseline).parameters) == ["features", "cfg"]
    w = cfg["baseline"]["weights"]
    assert set(w) == set(COMPONENTS) and all(isinstance(v, int | float) for v in w.values())
    # No label / deposit / GA-potential column can influence the score: adding them changes nothing.
    df = toy(cfg, n=3, S2=[0.1, 0.5, 0.9], D3=0.5, P1=0.5, T2=0.5)
    noisy = df.assign(is_positive=[1, 0, 1], dist_to_deposit=[0.0, 5.0, 9.0], IOCG_Final=[0.9, 0.1, 0.5])
    pd.testing.assert_series_equal(compute_baseline(df, cfg)["score"], compute_baseline(noisy, cfg)["score"])


SCORES = REPO_ROOT / "data/outputs/baseline_scores.parquet"


@pytest.mark.skipif(not SCORES.exists(), reason="baseline not built")
def test_real_baseline_output(cfg):
    res = pd.read_parquet(SCORES)
    eps = cfg["baseline"]["epsilon"]
    assert res["score"].between(100 * eps - 1e-9, 100).all()
    logs = res[[f"logcontrib_{c}" for c in COMPONENTS]].sum(axis=1)
    assert np.max(np.abs(logs - np.log(res["score"] / 100))) < 1e-9
    assert res["percentile"].max() == 100.0
