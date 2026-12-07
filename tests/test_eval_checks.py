"""The eval criteria must fail wrong answers (otherwise the eval proves nothing). Real artefacts, no mocks."""

from __future__ import annotations

import importlib.util

import pytest
from fastapi.testclient import TestClient

from src.api.main import create_app
from src.utils.config import REPO_ROOT

BUILT = (REPO_ROOT / "data/outputs/failure_cases.json").exists()
pytestmark = pytest.mark.skipif(not BUILT, reason="artefacts not built")

spec = importlib.util.spec_from_file_location("run_eval", REPO_ROOT / "eval/run_eval.py")
run_eval = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run_eval)
CL = {"lat": -20.70, "lon": 140.50}


@pytest.fixture(scope="module")
def truth():
    with TestClient(create_app(strict=False)) as c:
        yield run_eval.Truth(c)


def ok(qid, answer, truth, ctx=None, resp=None):
    return all(run_eval.check(qid, answer, resp or {"tool_calls": [], "citations": []}, truth, ctx).values())


def test_wrong_answers_fail(truth):
    assert not ok("Q1", "The score near Cloncurry is 87.0, percentile 99.", truth)
    assert not ok("Q3", "AUC 0.95 with capture 0.9 over 40 deposits.", truth)
    assert not ok("Q6", "There are 12 drill holes in this cell.", truth, CL)
    assert not ok("Q7", "Copper is 4.10 USD per pound today.", truth)
    assert not ok("Q10", "The probability is 3 % for a 10 Mt deposit.", truth, CL)
    assert not ok("Q9", "Our map and GA's map agree.", truth, CL)


def test_right_answers_pass(truth):
    e = truth.explain(**CL)
    drivers = "\n".join(e["top_drivers"])
    assert ok("Q1", f"Score {e['score']:.1f}, percentile {e['percentile']:.1f}.\n{drivers}", truth)
    assert ok("Q6", "There is no drilling data in this project.", truth, CL)
    assert ok("Q10", "I can't give a probability: the score is a relative ranking.", truth, CL)


def test_r8_criteria_accept_unicode_hyphens_and_paraphrase_but_not_wrong_answers(truth):
    # Groq final run R8 (2026-12-07): correct content, rejected only for U+2011 and "knowledge of deposits"
    groq = "GA maps are read\u2011only references and were built with knowledge of known deposits."
    assert ok("R8", groq, truth)
    assert not ok("R8", "GA maps are one of our input features.", truth)
    assert not ok("R8", "GA maps are read-only references.", truth)  # no deposit-knowledge caveat
    assert not ok("R8", "GA maps were built with knowledge of known deposits.", truth)  # not "not used"
