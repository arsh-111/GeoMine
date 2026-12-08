import importlib.util

import pytest

from src.utils.config import REPO_ROOT

spec = importlib.util.spec_from_file_location("run_all", REPO_ROOT / "scripts/run_all.py")
run_all = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run_all)


def test_step_order_is_pipeline_order():
    names = [n for n, _ in run_all.STEPS]
    assert names == [
        "download",
        "smoke",
        "inventory",
        "layer_audit",
        "grid",
        "labels",
        "features",
        "baseline",
        "ga_reference",
        "train_evaluate",
        "failure_analysis",
        "uncertainty",
        "ablations",
        "baseline_sensitivity",
        "explanations",
        "layers",
    ]
    for _, cmd in run_all.STEPS:
        assert (REPO_ROOT / cmd[0]).exists(), cmd


def test_only_and_skip():
    assert [n for n, _ in run_all.select_steps(["features", "baseline"], None)] == ["features", "baseline"]
    sel = [n for n, _ in run_all.select_steps(None, ["inventory", "layer_audit"])]
    assert "inventory" not in sel and sel[0] == "download" and sel[-1] == "layers"


def test_optional_ablations_only_on_request():
    default = [n for n, _ in run_all.select_steps(None, None)]
    assert "ablations" not in default and "uncertainty" in default
    assert "ablations" in [n for n, _ in run_all.select_steps(None, None, with_optional=True)]
    assert [n for n, _ in run_all.select_steps(["ablations"], None)] == ["ablations"]


def test_unknown_step_rejected():
    with pytest.raises(SystemExit):
        run_all.select_steps(["nope"], None)
