"""Agent loop regressions: bounded regeneration after failed grounding, multi-turn history, withheld
ungrounded answers, key parsing, semantic grounding checks (mislabelled numbers, misreadings).

MOCKED UNIT TESTS for the LLM side (httpx.MockTransport, no network); these are NOT evaluation results.
The grounding tests are pure. Tests that call tools use the built artefacts (skipped when absent).
"""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from src.analyst.grounding import GroundingValidator
from src.analyst.service import Analyst, Settings
from tests.test_groq_provider import (
    CLONCURRY_Q,
    EXPLAIN_CALL,
    FAKE_KEY,
    GOOD_ANSWER,
    groq_settings,
    needs_data,
    no_real_network,  # noqa: F401  (autouse fixture: refuse real HTTP)
    scripted,
)

V = GroundingValidator()
PAYLOAD = {"cell_id": "c_374_399", "score": 44.4, "percentile": 91.3, "mean_fold_auc": 0.903, "n_pos": 25}


# ---------------------------------------------------------------- semantic grounding (pure) ----------------
def test_percentile_presented_as_score_is_flagged():
    g = V.check("Cell c_374_399 has a score of 91.3.", [PAYLOAD])
    assert not g.grounded and g.mislabeled and not g.unsupported  # number exists, wrong label
    assert V.check("Cell c_374_399 has a score of 44.4, percentile 91.3.", [PAYLOAD]).grounded
    assert not V.check("It sits at percentile 44.4.", [PAYLOAD]).grounded


def test_auc_label_must_match_an_auc_value():
    assert V.check("Mean-fold AUC 0.903 on 25 positive cells.", [PAYLOAD]).grounded
    g = V.check("AUC of 91.3 overall.", [PAYLOAD])
    assert not g.grounded and g.mislabeled


def test_untyped_sources_do_not_trigger_mislabel():
    # GA reference values live under keys like 'final': a 'GA score 0.53' is not a mislabel
    assert V.check("GA's score 0.53 here.", [{"ga": {"final": 0.53}}]).grounded


@pytest.mark.parametrize(
    "text,ok",
    [
        ("The AUC of 0.903 means 90 % accuracy.", False),
        ("AUC is a ranking measure, not accuracy.", True),
        ("These targets guarantee a discovery.", False),
        ("A high score does not guarantee a deposit.", True),
        ("All other cells are confirmed negatives.", False),
        ("Unlabelled cells are not confirmed negatives.", True),
    ],
)
def test_misreadings_flagged_unless_negated(text, ok):
    g = V.check(text, [PAYLOAD, {"x": 0.9}])
    assert (not g.wording_violations) is ok


def test_negative_coordinates_lists_and_percent_conversions():
    src = [{"lat": -20.6977, "lon": 140.4941, "capture@10": 0.72, "km": 13.4}]
    text = "1. Cell at -20.70, 140.49: captures 72 % of deposits at 10 % of the area, 13.4 km away."
    assert V.check(text, src).grounded
    assert not V.check("Cell at -20.70, 140.49 is 134 km away.", src).grounded  # km, not 10x


def test_unicode_thousands_separators_are_one_number():
    # Groq eval run 1 (initial): "17 428 cells" (narrow no-break space) was split into 17 and 428
    src = [{"n_cells": 17428, "other": 5650}]
    for text in ("17 428 cells", "17,428 cells", "17 428 cells", "5 650 cells"):
        g = V.check(text, src)
        assert g.grounded and g.numbers_checked == [text.split(" cells")[0]], text
    assert not V.check("17 429 cells", src).grounded


# ---------------------------------------------------------------- settings ---------------------------------
def test_key_with_inline_comment_is_trimmed(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", f"{FAKE_KEY} # personal key")
    assert Settings.from_env().groq_api_key == FAKE_KEY
    monkeypatch.setenv("GROQ_API_KEY", "")
    assert Settings.from_env().groq_api_key == ""


# ---------------------------------------------------------------- agent loop (mocked Groq) -----------------
@pytest.fixture(scope="module")
def store():
    from src.api.store import ArtefactStore

    return ArtefactStore()


def ask(store, replies, question=CLONCURRY_Q, context=None, history=None):
    transport, seen = scripted(replies)
    r = Analyst(store, groq_settings(), groq_transport=transport, sleep=lambda s: None).ask(
        question, context, history
    )
    return r, seen


BAD = {"role": "assistant", "content": "Cell c_374_399 scores 97.5, percentile 99.9."}


@needs_data
def test_failed_grounding_is_regenerated_once_with_feedback(store):
    r, seen = ask(store, [EXPLAIN_CALL, BAD, GOOD_ANSWER])
    assert r["provider"] == "groq" and r["regenerated"] and r["grounded"] and not r["fallback_used"]
    assert r["llm_model"] == "mock-model"
    assert [a["stage"] for a in r["attempts"]] == ["initial", "regenerated"]
    assert [a["ok"] for a in r["attempts"]] == [False, True]
    feedback = json.loads(seen[-1].content)["messages"][-1]
    assert feedback["role"] == "user" and "97.5" in feedback["content"] and "grounding" in feedback["content"]
    # the tool result from the first round is still in the conversation sent for the rewrite
    assert any(m["role"] == "tool" for m in json.loads(seen[-1].content)["messages"])


@needs_data
def test_regeneration_is_bounded_then_deterministic(store):
    r, seen = ask(store, [EXPLAIN_CALL, BAD, BAD, BAD])
    assert len(seen) == 3  # tool round + answer + exactly one rewrite
    assert r["provider"] == "deterministic" and r["fallback_used"] and r["grounded"]
    assert [a["stage"] for a in r["attempts"]] == ["initial", "regenerated"]
    assert "97.5" not in r["answer"]  # the unsupported claim never reaches the user


@needs_data
def test_history_goes_to_the_llm_but_is_not_evidence(store):
    hist = [
        {"question": "Explain Cloncurry (-20.70, 140.50).", "answer": "It scores 44.4 (percentile 91.3)."}
    ]
    no_tool = {"role": "assistant", "content": "As I said, it scores 44.4."}
    r, seen = ask(store, [no_tool, no_tool], question="What was its score again?", history=hist)
    msgs = json.loads(seen[0].content)["messages"]
    assert [m["role"] for m in msgs] == ["system", "user", "assistant", "user"]
    assert msgs[2]["content"] == hist[0]["answer"]
    # 44.4 is only in a client-supplied earlier answer: no tool call -> rejected, deterministic answer
    assert r["provider"] == "deterministic" and "<no successful tool call>" in r["fallback_reason"]


@needs_data
def test_location_less_cell_question_asks_for_a_location_without_calling_the_llm(store):
    # eval C2.1 (2026-12-07): Groq silently picked the top-ranked cell for "which component limits the score?"
    r, seen = ask(store, [], question="Which component limits the score most?")
    assert seen == [] and r["provider"] == "deterministic" and r["intent"] == "needs_location"
    assert "Which location do you mean?" in r["answer"] and r["grounded"] and not r["fallback_used"]
    # with an earlier located turn, the same follow-up goes to the LLM (history test above)
    hist = [{"question": "Explain Cloncurry (-20.70, 140.50).", "answer": "..."}]
    no_tool = {"role": "assistant", "content": "It is limited by deposition."}
    _, seen = ask(store, [no_tool, no_tool], question="Which component limits it most?", history=hist)
    assert seen


@needs_data
def test_deterministic_follow_up_reuses_the_last_asked_location(store):
    a = Analyst(store, Settings(provider="deterministic"))
    hist = [{"question": "What is the score at Tennant Creek (-19.65, 134.19)?", "answer": "..."}]
    r = a.ask("Which layer contributes most?", None, hist)
    assert r["grounded"] and r["tool_calls"][0]["args"] == {"lat": -19.65, "lon": 134.19}
    # a fresh conversation (no history) shares nothing: it asks for a location
    r2 = a.ask("Which layer contributes most?")
    assert not r2["tool_calls"]


@needs_data
def test_ungrounded_final_answer_is_withheld(store, monkeypatch):
    a = Analyst(store, Settings(provider="deterministic"))
    from src.analyst.providers.base import ProviderAnswer

    def lying(question, context, tb, history=None):
        tb.call("get_metadata", {})
        return ProviderAnswer("The AUC is 0.999 on 900 deposits.", "x")

    monkeypatch.setattr(a.deterministic, "answer", lying)
    r = a.ask("How good is the model?")
    assert not r["grounded"] and "0.999" not in r["answer"] and "not showing" in r["answer"]
    assert r["attempts"][-1]["stage"] == "withheld"


# ---------------------------------------------------------------- API contract -----------------------------
@needs_data
def test_ask_accepts_bounded_history_and_reports_model_fields():
    from src.api.main import create_app

    with TestClient(create_app(strict=False)) as c:
        turn = {"question": "Explain Cloncurry (-20.70, 140.50).", "answer": "..."}
        r = c.post("/ask", json={"question": "Which component contributes most?", "history": [turn]})
        assert r.status_code == 200
        j = r.json()
        assert "llm_model" in j and "regenerated" in j and "mislabeled" in j["grounding"]
        assert c.post("/ask", json={"question": "x", "history": [turn] * 7}).status_code == 422
        bad = {"question": "x", "history": [{"question": "", "answer": "a"}]}
        assert c.post("/ask", json=bad).status_code == 422


@needs_data
def test_analyst_tools_return_the_same_facts_as_the_rest_api():
    """The tools call the same service functions as the routes (in-process, no HTTP self-call): the facts an
    answer is grounded on are the facts a user sees through the API."""
    from src.analyst.tools import Toolbox
    from src.api.main import create_app

    with TestClient(create_app(strict=False)) as c:
        tb = Toolbox(c.app.state.store)
        lat, lon = -20.70, 140.50
        rest, tool = c.get("/explain", params={"lat": lat, "lon": lon}).json(), tb.explain_cell(lat, lon)
        assert tool["cell_id"] == rest["cell_id"]
        assert tool["score"] == pytest.approx(rest["score"], abs=0.05)
        assert tool["percentile"] == pytest.approx(rest["percentile"], abs=0.05)
        assert tool["coverage"]["confidence"] == rest["coverage"]["confidence"]
        cell = c.get("/cell", params={"lat": lat, "lon": lon}).json()
        assert tb.get_cell(lat, lon)["score"] == pytest.approx(cell["score"], abs=0.05)
        rt = c.get("/targets", params={"n": 5, "min_km_from_known": 10}).json()["targets"]
        tt = tb.get_targets(5, 10)["targets"]
        assert [t["cell_id"] for t in tt] == [t["cell_id"] for t in rt]
        meta = c.get("/meta").json()["validation"]["n_deposits_tested"]
        assert tb.get_metadata()["validation"]["n_deposits_tested"] == meta
