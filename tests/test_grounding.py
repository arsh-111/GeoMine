"""Grounding validator (CLAUDE.md §11/§12): supported, unsupported and rounded numbers; identifiers;
percentages; wording. Pure unit tests (no data, no mocks needed)."""

from __future__ import annotations

from src.analyst.grounding import GroundingValidator, extract_numbers, payload_numbers

V = GroundingValidator()
PAYLOAD = {
    "cell_id": "c_374_399",
    "lat": -20.6977,
    "lon": 140.4941,
    "score": 44.4,
    "percentile": 91.3,
    "capture@10": 0.72,
    "top_drivers": ["-37.0 pts (deposition): limited deposition evidence (component 0.12 of 1)"],
}


def test_supported_and_rounded_numbers_pass():
    ans = "Cell c_374_399 (20.698°S, 140.494°E) scores 44.4, percentile 91.3; deposition 0.12, -37.0 pts."
    r = V.check(ans, [PAYLOAD])
    assert r.grounded, r.unsupported
    # coarser rounding of a source value is fine; 20.7 S matches lat -20.6977 (signs are not compared)
    assert V.check("about 20.7°S and score 44", [PAYLOAD]).grounded


def test_unsupported_numbers_are_flagged():
    r = V.check("The score is 47.2 and there are 13 drill holes.", [PAYLOAD])
    assert not r.grounded
    assert r.unsupported == ["47.2", "13"]


def test_rounding_tolerance_is_tied_to_shown_precision():
    assert not V.check("percentile 91.4", [PAYLOAD]).grounded  # 91.3 shown with 1 decimal: 91.4 is wrong
    assert V.check("percentile 91", [PAYLOAD]).grounded


def test_percent_matches_fraction_and_small_counts_are_whitelisted():
    assert V.check("capture 72 % of deposit cells in the top 10 % of the area", [PAYLOAD]).grounded
    assert not V.check("capture 73 %", [PAYLOAD]).grounded
    assert V.check("the top 3 drivers and 5 targets", []).grounded
    assert not V.check("25 positive cells", []).grounded  # not small, not a constant, no source


def test_question_numbers_and_constants_are_allowed():
    assert V.check(
        "A 10 Mt deposit cannot be assessed.", [], question="probability of a 10 Mt deposit"
    ).grounded
    assert V.check("2 km cells and 50 km CV blocks in EPSG:3577", []).grounded


def test_identifiers_are_not_quantities():
    nums = [n.text for n in extract_numbers("cell c_297_77, layers S6 and T1b1, model baseline-363212d8, Q8")]
    assert nums == []
    assert [n.text for n in extract_numbers("p91 and 1,234.5 and −37.0")] == ["91", "1,234.5", "−37.0"]


def test_payload_numbers_include_numbers_inside_strings():
    vals = payload_numbers({"a": [1.5, {"t": "within 30 km of rocks"}], "flag": True})
    assert 1.5 in vals and 30.0 in vals and 1.0 not in vals  # booleans are not numbers


def test_probability_wording_flagged_unless_negated():
    assert V.check("The probability of a deposit here is high.", []).wording_violations
    assert V.check("There is a good chance of copper here.", []).wording_violations
    assert not V.check("This is a relative ranking, not a probability.", []).wording_violations
    assert not V.check("I can't give the likelihood of a deposit.", []).wording_violations
