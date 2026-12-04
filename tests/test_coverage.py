"""Coverage / reliability tests: offshore polygon, thin rule, confidence levels, a real Q8 cell."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.explanations.coverage import build_flags, confidence, offshore_mask, thin_layers
from src.utils.config import REPO_ROOT, load_yaml

PLACES, GRID, ECFG = load_yaml("places"), load_yaml("grid"), load_yaml("explanations")


def test_offshore_polygon_on_diagnostic_points():
    for kind, pts in GRID["diagnostic_points"].items():
        lon = np.array([p[0] for p in pts.values()])
        lat = np.array([p[1] for p in pts.values()])
        assert offshore_mask(lon, lat, PLACES).all() == (kind == "sea"), kind
    for name in ("cloncurry", "tennant_creek", "mount_isa"):
        p = PLACES["places"][name]
        assert not offshore_mask(np.array([p["lon"]]), np.array([p["lat"]]), PLACES)[0]
    assert PLACES["offshore"]["gulf_of_carpentaria"]["approximate"] is True


KNOWN = REPO_ROOT / "data/processed/known_deposits.parquet"


@pytest.mark.skipif(not KNOWN.exists(), reason="labels not built")
def test_no_known_deposit_is_offshore():
    k = pd.read_parquet(KNOWN)
    assert len(k) == 113 and k.strict_iocg.sum() == 28
    assert not offshore_mask(k.lon.to_numpy(), k.lat.to_numpy(), PLACES).any()


def test_thin_rule_score_level():
    pts = pd.DataFrame({"S6": [8.0, 2.0, 0.0], "P4": [1.0, 0.0, 0.0], "S2": [1.0, 8.0, 0.0]})
    fcfg = {
        "components": {
            "source": {
                "features": [
                    {"layer": "a", "ga_criterion": "S6", "kind": "ordinal", "thin": ["coarse_geophysics"]},
                    {"layer": "b", "ga_criterion": "S2", "kind": "binary"},
                ]
            },
            "pathway": {
                "features": [
                    {"layer": "c", "ga_criterion": "P4", "kind": "ordinal", "thin": ["coarse_geophysics"]}
                ]
            },
        }
    }
    out = thin_layers(pts, fcfg, ["coarse_geophysics"], 0.75)
    assert out.tolist() == ["S6,P4", "", ""]  # 90 % thin; 20 % thin; no evidence


def test_confidence_levels():
    base = dict(
        missing_layers="",
        thin_layers="",
        footprint_frac=1.0,
        dist_iocg_km=10.0,
        pct_std=1.0,
        percentile=50.0,
        pct_A=50.0,
        offshore=False,
    )
    rows = [
        base,
        {**base, "thin_layers": "S6"},
        {**base, "thin_layers": "S6", "missing_layers": "D3"},
        {**base, "dist_iocg_km": 500.0},
        {**base, "pct_std": 30.0, "pct_A": 99.0},
        {**base, "thin_layers": "S6", "pct_std": 30.0},
        {**base, "offshore": True},
    ]
    flags = build_flags(pd.DataFrame(rows), ECFG)
    assert confidence(flags).tolist() == ["high", "medium", "low", "high", "medium", "low", "low"]


TABLE = REPO_ROOT / "data/outputs/cell_table.parquet"


@pytest.mark.skipif(not TABLE.exists(), reason="cell table not built")
def test_real_confidence_is_informative_and_q8_cell_exists():
    t = pd.read_parquet(TABLE, columns=["confidence", "percentile", "offshore", "flag_thin", "flag_missing"])
    share = t.confidence.value_counts(normalize=True)
    assert all(0.05 < share[lvl] < 0.8 for lvl in ("high", "medium", "low"))
    assert (t.loc[t.offshore, "confidence"] == "low").all()
    q8 = t[(t.percentile >= 90) & (t.confidence == "low") & ~t.offshore & (t.flag_thin | t.flag_missing)]
    assert len(q8) > 0
