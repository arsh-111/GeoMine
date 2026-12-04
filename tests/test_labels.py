"""Label tests (CLAUDE.md §12): step counts, snapping, de-dup, class rules, reproducibility w/o Appendix C."""

from __future__ import annotations

import copy

import pandas as pd
import pytest

from src.preprocessing.grid import build_grid_spec
from src.preprocessing.labels import build_labels
from src.utils.config import REPO_ROOT, load_yaml

IOCG, EH, TC = "Iron oxide copper-gold", "Ernest Henry-type copper-gold", "Tennant Creek-type copper-gold"


@pytest.fixture(scope="module")
def grid():
    return build_grid_spec(load_yaml("grid"))


@pytest.fixture
def cfg():
    c = copy.deepcopy(load_yaml("deposit_classes"))
    c["sensitivity"]["deposits"] = [{"name": "Overprint", "eno": 111, "reason": "toy"}]
    return c


STUDY = load_yaml("data_sources")["study_area"]


def _row(name, eno, group, typ, lon, lat):
    return {
        "Deposit": name,
        "Principal deposit environment": "x",
        "Principal deposit group": group,
        "Principal deposit type": typ,
        "ENO": eno,
        "Longitude": lon,
        "Latitude": lat,
    }


def write_toy(path, rows):
    pd.DataFrame(rows).to_excel(path, sheet_name="Australia", index=False)
    return path


def toy_rows():
    return [
        _row("A", 1, IOCG, TC, 134.2180, -19.6680),  # A and B: ~100 m apart -> same 2 km cell
        _row("B", 2, IOCG, TC, 134.2185, -19.6685),
        _row("C_far_south", 3, IOCG, EH, 140.57, -22.09),  # in brief bbox, south of raster footprint
        _row("D_no_xy", 4, IOCG, EH, None, None),
        _row("E_gold", 5, "Orogenic", "Orogenic gold", 134.0, -19.0),
        _row("F_ioa", 6, "Iron oxide apatite", "Magnetite-dominant iron oxide-apatite", 139.0, -20.0),
        _row("Overprint", 111, "Supergene", "Supergene/oxide copper", 140.48, -21.578),
        _row("G_outside_bbox", 7, IOCG, EH, 125.0, -30.0),
    ]


def test_step_counts_snapping_and_dedup(tmp_path, cfg, grid):
    res = build_labels(write_toy(tmp_path / "a.xlsx", toy_rows()), cfg, grid, STUDY)
    c = res.counts.set_index("step")
    strict = c["strict_iocg"].tolist()
    assert c["all_deposits"].tolist()[:5] == [8, 7, 6, 5, 5]
    assert strict == [5, 4, 3, 2, 2, 1]  # last row: A+B collapse into one positive cell
    assert len(res.strict_cells) == 1 and res.strict_cells.iloc[0]["n_deposits"] == 2
    assert res.strict_cells.iloc[0]["deposits"] == "A; B"
    assert set(res.dropped["deposit"]) == {"D_no_xy", "G_outside_bbox", "C_far_south"}
    assert res.dropped.set_index("deposit").at["C_far_south", "step"].startswith("4.")


def test_snapped_cell_is_the_cell_containing_the_deposit(tmp_path, cfg, grid):
    res = build_labels(write_toy(tmp_path / "a.xlsx", toy_rows()), cfg, grid, STUDY)
    a = res.deposits.set_index("Deposit").loc["A"]
    assert a["cell_id"] == grid.lonlat_to_cell(134.2180, -19.6680)


def test_non_iocg_and_ioa_never_positive(tmp_path, cfg, grid):
    res = build_labels(write_toy(tmp_path / "a.xlsx", toy_rows()), cfg, grid, STUDY)
    assert not set(res.deposits["Deposit"]) & {"E_gold", "F_ioa"}


def test_sensitivity_is_separate_from_strict(tmp_path, cfg, grid):
    res = build_labels(write_toy(tmp_path / "a.xlsx", toy_rows()), cfg, grid, STUDY)
    assert "Overprint" not in "; ".join(res.strict_cells["deposits"])
    assert "Overprint" in "; ".join(res.sensitivity_cells["deposits"])
    assert len(res.sensitivity_cells) == len(res.strict_cells) + 1


def test_unexpected_principal_type_fails_loudly(tmp_path, cfg, grid):
    rows = toy_rows() + [_row("H_weird", 8, IOCG, "Some new type", 134.5, -19.5)]
    with pytest.raises(ValueError, match="unexpected principal type"):
        build_labels(write_toy(tmp_path / "a.xlsx", rows), cfg, grid, STUDY)


def test_missing_sensitivity_deposit_fails_loudly(tmp_path, cfg, grid):
    cfg["sensitivity"]["deposits"].append({"name": "Nope", "eno": 999, "reason": "toy"})
    with pytest.raises(ValueError, match="matched 0 rows"):
        build_labels(write_toy(tmp_path / "a.xlsx", toy_rows()), cfg, grid, STUDY)


def test_labels_read_only_appendix_a(tmp_path, cfg, grid, monkeypatch):
    """Behavioural check: the label build opens exactly one workbook (Appendix A) - never Appendix C."""
    opened = []
    real = pd.read_excel

    def spy(path, *a, **k):
        opened.append(str(path))
        return real(path, *a, **k)

    monkeypatch.setattr(pd, "read_excel", spy)
    toy = write_toy(tmp_path / "appendix_a.xlsx", toy_rows())
    assert not (tmp_path / "ref").exists()
    build_labels(toy, cfg, grid, STUDY)
    assert opened and set(opened) == {str(toy)}


REAL_A = REPO_ROOT / "data/raw/149917_01_1.xlsx"


@pytest.mark.skipif(not REAL_A.exists(), reason="Appendix A not downloaded")
def test_real_label_counts(grid):
    res = build_labels(REAL_A, load_yaml("deposit_classes"), grid, STUDY)
    c = res.counts.set_index("step")
    assert c["all_deposits"].tolist()[:3] == [1094, 1069, 178]
    assert c["strict_iocg"].tolist()[2:4] == [29, 28]  # brief bbox -> raster footprint
    assert res.dropped.query("set == 'strict'").set_index("deposit").loc["Osborne", "step"].startswith("4.")
    assert len(res.strict_cells) <= 28
    assert res.strict_cells["n_deposits"].sum() == c["strict_iocg"].iloc[4]
