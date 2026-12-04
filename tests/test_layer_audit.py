"""Layer audit + leakage guards (CLAUDE.md rules 1, 2, 6; §12 leakage tests)."""

from __future__ import annotations

import copy
import re

import pandas as pd
import pytest

from src.features.layer_audit import classify_inventory, feature_entries
from src.utils.config import REPORTS_DIR, load_yaml

INV = REPORTS_DIR / "gdb_inventory.csv"
# Anything that smells like GA potential outputs or deposit-derived layers must never be a feature.
DENY = re.compile(r"(^IOCG_|potential|prospectiv|deposit|occurrence|mine|prospect)", re.I)


@pytest.fixture
def cfg():
    return copy.deepcopy(load_yaml("features"))


def test_no_ga_potential_or_deposit_layer_is_a_feature(cfg):
    for f in feature_entries(cfg):
        assert not DENY.search(f["layer"]), f["layer"]
    baseline = set(cfg["layer_audit"]["baseline_only"]["layers"])
    assert not baseline & {f["layer"] for f in feature_entries(cfg)}


def test_every_component_has_features_and_valid_tags(cfg):
    assert set(cfg["components"]) == {"source", "energy", "pathway", "deposition"}
    for comp, spec in cfg["components"].items():
        assert spec["features"], comp
    for f in feature_entries(cfg):
        assert f["kind"] in {"binary", "ordinal", "continuous"}
        assert set(f.get("thin", [])) <= {"coarse_geophysics", "low_ga_confidence"}
        assert f.get("missing") in (None, "zero_is_missing")
    layers = [f["layer"] for f in feature_entries(cfg)]
    assert len(layers) == len(set(layers))


def test_ga_letter_maps_to_component(cfg):
    letter = {"S": "source", "D": "energy", "P": "pathway", "T": "deposition"}
    for f in feature_entries(cfg):
        assert letter[f["ga_criterion"][0]] == f["component"], f["layer"]


@pytest.mark.skipif(not INV.exists(), reason="inventory not generated")
def test_real_inventory_fully_classified(cfg):
    inv = pd.read_csv(INV)
    audit = classify_inventory(inv, cfg)
    expected = inv["kind"].isin(["raster", "vector", "table"]).sum()
    assert len(audit) == expected
    assert set(audit["decision"]) <= {"feature", "baseline_only", "excluded"}
    assert (audit["decision"] == "feature").sum() == 31
    assert (audit["decision"] == "baseline_only").sum() == 10
    assert audit.loc[audit.decision == "feature", "container"].eq("IOCG_Input_Data.gdb").all()


def _toy_inv(cfg):
    src = cfg["source_container"]
    rows = [{"gdb": src, "name": f["layer"], "kind": "raster"} for f in feature_entries(cfg)]
    rows += [
        {"gdb": "IOCG_Prospectivity.gdb", "name": n, "kind": "raster"}
        for n in cfg["layer_audit"]["baseline_only"]["layers"]
    ]
    rows += [
        {"gdb": e["container"], "name": e["name"], "kind": "raster"} for e in cfg["layer_audit"]["excluded"]
    ]
    return pd.DataFrame(rows)


def test_unclassified_layer_fails(cfg):
    inv = pd.concat(
        [_toy_inv(cfg), pd.DataFrame([{"gdb": "IOCG_Input_Data.gdb", "name": "NEW_LAYER", "kind": "raster"}])]
    )
    with pytest.raises(ValueError, match="NEW_LAYER"):
        classify_inventory(inv, cfg)


def test_double_classification_fails(cfg):
    cfg["layer_audit"]["excluded"].append(
        {"container": "IOCG_Input_Data.gdb", "name": "S2_norm_int", "reason": "toy"}
    )
    with pytest.raises(ValueError, match="S2_norm_int"):
        classify_inventory(_toy_inv(cfg).drop_duplicates(), cfg)


def test_dangling_config_entry_fails(cfg):
    inv = _toy_inv(cfg)
    inv = inv[inv["name"] != "T3_norm_int"]
    with pytest.raises(ValueError, match="matching no inventory layer"):
        classify_inventory(inv, cfg)


def test_ga_potential_layer_cannot_be_promoted_to_feature(cfg):
    cfg["components"]["source"]["features"].append(
        {"layer": "IOCG_Final_S_norm", "ga_criterion": "S9", "kind": "continuous"}
    )
    f = {x["layer"] for x in feature_entries(cfg)}
    assert any(DENY.search(x) for x in f)  # the denylist guard above would catch this config


def test_feature_notes_are_specific():
    """Driver text comes from these notes: no generic 'criterion X, sub-class y' wording."""
    import re

    from src.features.layer_audit import feature_entries
    from src.utils.config import load_yaml

    generic = re.compile(r"criterion [SDPT]\d|sub-class [a-z0-9]|inversion proxy class", re.I)
    entries = feature_entries(load_yaml("features"))
    bad = [e["ga_criterion"] for e in entries if generic.search(e.get("note", ""))]
    assert not bad, bad
