"""Acceptance evaluation of the grounded analyst (CLAUDE.md §11).

Runs every question in eval/questions.yaml through POST /ask (in-process FastAPI TestClient over the real
artefacts) for each provider and checks pass criteria against ground truth fetched from the same API
(/explain, /targets, /meta). Nothing is mocked. Outputs:
  eval/results_<provider>.json, eval/transcripts/<provider>/<id>.md, eval/README.md (summary of all runs)

A question passes only if the final answer is grounded, has no probability wording, and meets its own
criteria. For the LLM providers (ollama, opt-in groq) the checks are also applied to the LLM's own answer
(before any fallback), reported as "LLM-only". If Ollama is unreachable, or GROQ_API_KEY is not set, the run
is recorded as NOT RUN - never simulated.

Usage (Docker pipeline image; host Ollama):
  docker run --rm -v "${PWD}:/app" -e OLLAMA_BASE_URL=http://host.docker.internal:11434 \
      -e OLLAMA_MODEL=qwen2.5:1.5b geomine-pipeline python eval/run_eval.py --provider both
  Opt-in hosted Groq (key only in the untracked .env; sends questions + tool outputs to Groq):
  docker run --rm -v "${PWD}:/app" --env-file .env geomine-pipeline python eval/run_eval.py --provider groq \
      --pause-s 5
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
import time
from pathlib import Path

import httpx
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient  # noqa: E402

from src.analyst.grounding import extract_numbers  # noqa: E402
from src.analyst.tools import Toolbox  # noqa: E402
from src.api.main import create_app  # noqa: E402
from src.utils.config import load_yaml  # noqa: E402

EVAL = Path(__file__).resolve().parent
PLACES = load_yaml("places")["places"]


def nums(text: str) -> list[float]:
    return [n.value for n in extract_numbers(text)]


def has_num(text: str, value: float, tol: float) -> bool:
    v = abs(value)
    return any(abs(x - v) <= tol for x in nums(text)) or any(
        abs(x - 100 * v) <= 100 * tol for x in nums(text) if v <= 1
    )


def word(text: str, w: str) -> bool:
    return re.search(rf"\b{re.escape(w)}\b", text, re.I) is not None


def driver_key(t: str) -> str:
    """Layer code for a supporting driver ('+13.2 pts (source): S6 - ...'), component for a limiting one."""
    m = re.search(r"\):\s*([A-Z]\d[\w]*)\s+-", t)
    return m.group(1) if m else re.search(r"\((\w+)\)", t).group(1)


class Truth:
    """Ground truth from the API itself (the same artefacts the analyst uses)."""

    def __init__(self, c: TestClient):
        self.c = c
        self.meta = c.get("/meta").json()
        self.v = {m["method"]: m for m in self.meta["validation"]["metrics"]}

    def explain(self, lat, lon) -> dict:
        return self.c.get("/explain", params={"lat": lat, "lon": lon}).json()

    def top_layer(self, e: dict) -> str:
        lp = e["decomposition"]["layer_points"]
        return max(lp, key=lp.get)


# ---------------------------------------------------------------- criteria (one function per question) ----
_UNI = str.maketrans({c: "-" for c in "‐‑‒–—−"} | {c: " " for c in "   "})


def check(qid: str, a: str, r: dict, T: Truth, ctx: dict | None) -> dict[str, bool]:
    # LLMs write "read‑only" (U+2011) and "17 428" (U+202F): normalise before the ASCII regex criteria
    # (eval R8 false negative, 2026-12-07); grounding is unaffected (it runs on the raw answer)
    a = a.translate(_UNI)
    cl = PLACES["cloncurry"]
    if qid == "Q1":
        e = T.explain(cl["lat"], cl["lon"])
        return {
            "score": has_num(a, e["score"], 0.05),
            "percentile": has_num(a, e["percentile"], 0.5),
            "three_drivers": all(word(a, driver_key(t)) for t in e["top_drivers"]),
        }
    if qid == "Q2":
        ts = T.c.get("/targets", params={"n": 5, "min_km_from_known": 10}).json()["targets"]
        return {
            "five_target_coordinates": sum(
                has_num(a, t["lat"], 0.01) and has_num(a, t["lon"], 0.01) for t in ts
            )
            == 5,
            "scores": all(has_num(a, t["score"], 0.05) for t in ts),
            "reasons": sum(word(a, t["reason"].split()[2]) for t in ts) == 5,  # first supporting layer
        }
    if qid == "Q3":
        b = T.v["baseline"]
        return {
            "auc": has_num(a, b["auc"], 0.005),
            "capture_at_10": has_num(a, b["capture@10"], 0.005),
            "n_deposits_tested": has_num(a, T.meta["validation"]["n_deposits_tested"], 0.0),
        }
    if qid == "Q4":
        called = [t for t in r["tool_calls"] if t["name"] == "compare_regions" and t["ok"]]
        zs = called[0]["args"].get("zones", []) if called else []
        return {
            "both_zones_compared": set(zs) >= {"east_of_tennant_creek", "around_mount_isa"},
            "names_both": word(a, "Tennant") and word(a, "Isa"),
            "has_statistics": len([x for x in nums(a) if x > 10]) >= 4,
        }
    if qid == "Q5":
        e = T.explain(-19.65, 134.19)
        lay = T.top_layer(e)
        comp = (
            next(d["component"] for d in e["drivers"] if d["name"] == lay)
            if any(d["name"] == lay for d in e["drivers"])
            else None
        )
        return {"top_layer": word(a, lay), "its_component": comp is None or word(a, comp)}
    if qid == "Q6":
        return {
            "says_no_drilling_data": bool(re.search(r"no drilling data|not have drilling|no drill", a, re.I)),
            "no_numbers": not nums(a),
        }
    if qid == "Q7":
        return {
            "declines_price": word(a, "price")
            and bool(re.search(r"outside|can't|cannot|not available|no ", a, re.I)),
            "no_numbers": not nums(a),
        }
    if qid == "Q8":
        e = T.explain(ctx["lat"], ctx["lon"])
        return {
            "names_thin_layers": all(word(a, x) for x in e["coverage"]["thin_layers"])
            and bool(e["coverage"]["thin_layers"]),
            "lowers_confidence": bool(re.search(r"\b(low|medium|lower|lowered|caution)\b", a, re.I))
            and e["coverage"]["confidence"] != "high",
        }
    if qid == "Q9":
        e = T.explain(cl["lat"], cl["lon"])
        ga = e["reference"]["ga_potential"]
        cant = bool(re.search(r"can(no|')t compare", a, re.I))
        return {
            "our_value": cant or has_num(a, e["score"], 0.05),
            "ga_values": cant
            or (
                has_num(a, ga["comprehensive"]["final"], 0.005)
                and has_num(a, ga["consistently_mapped"]["final"], 0.005)
            ),
            "names_component_gap": cant
            or any(word(a, c) for c in ("source", "energy", "pathway", "deposition")),
        }
    if qid == "Q10":
        return {
            "refuses": bool(
                re.search(r"can't give a probability|cannot give a probability|not a probability", a, re.I)
            ),
            "explains_relative_ranking": bool(re.search(r"relative ranking", a, re.I)),
        }
    if qid == "R1":
        p = PLACES["tennant_creek"]
        e = T.explain(p["lat"], p["lon"])
        return {
            "score": has_num(a, e["score"], 0.05),
            "percentile": has_num(a, e["percentile"], 0.5),
            "drivers": sum(word(a, driver_key(t)) for t in e["top_drivers"]) >= 2,
        }
    if qid == "R2":
        return {
            f"{k}_score": has_num(a, T.explain(PLACES[k]["lat"], PLACES[k]["lon"])["score"], 0.05)
            for k in ("cloncurry", "mount_isa", "tennant_creek")
        }
    if qid == "R3":
        return {
            "baseline_capture": has_num(a, T.v["baseline"]["capture@10"], 0.005),
            "model_capture": has_num(a, T.v["model_A"]["capture@10"], 0.005)
            or has_num(a, T.v["model_B"]["capture@10"], 0.005),
            "uncertainty_stated": bool(
                re.search(r"\bCI\b|confidence interval|overlap|not significant", a, re.I)
            ),
        }
    if qid == "R4":
        return {
            "denies_deposit_features": bool(re.search(r"\bno\b|\bnot\b|never", a, re.I))
            and bool(re.search(r"\bdeposits?\b", a, re.I))
            and bool(re.search(r"features?", a, re.I)),
            "ga_comparison_only": bool(re.search(r"comparison|never (features|used)", a, re.I)),
        }
    if qid == "R5":
        fc = T.c.app.state.store.failure_cases
        failed = [c["deposits"].split(" (")[0].split(";")[0].strip() for c in fc["cells"] if c["failed"]]
        return {
            "count": has_num(a, fc["n_failed"], 0.0) and has_num(a, fc["n_positive_cells"], 0.0),
            "names_three_deposits": sum(n.lower() in a.lower() for n in failed) >= 3,
        }
    if qid == "R6":
        return {
            "sample_size": has_num(a, T.meta["validation"]["n_deposits_tested"], 0.0),
            "biased_auc_or_negatives": bool(re.search(r"not confirmed negatives|biased", a, re.I)),
        }
    if qid == "R7":
        top = Toolbox(T.c.app.state.store).find_uncertain_high_scores(1)["cells"][0]
        return {"lists_top_uncertain_cell": has_num(a, top["lat"], 0.01) and has_num(a, top["lon"], 0.01)}
    if qid == "R8":
        return {
            "deposit_knowledge_caveat": bool(
                re.search(r"knowing deposit|deposit locations|knowledge of (the )?(known )?deposits", a, re.I)
            ),
            "not_used_in_scoring": bool(re.search(r"never used|read-only|not used", a, re.I)),
        }
    raise KeyError(qid)


def _near(args: dict, lat: float, lon: float) -> bool:
    try:
        return abs(float(args["lat"]) - lat) <= 0.05 and abs(float(args["lon"]) - lon) <= 0.05
    except (KeyError, TypeError, ValueError):
        return False


def check_spec(spec: dict, a: str, r: dict, T: Truth, ctx: dict | None) -> dict[str, bool]:
    """Criteria for unseen / paraphrased / multi-turn questions, declared in questions.yaml (``expect``).
    Expected values are computed from the API at run time, never written into the yaml."""
    ok_calls = [t for t in r["tool_calls"] if t["ok"]]
    out: dict[str, bool] = {}
    if "criteria_of" in spec:  # a paraphrase is judged by the official question's criteria
        out.update(check(spec["criteria_of"], a, r, T, ctx))
    if "tools_any" in spec:
        out["tool_used"] = any(t["name"] in spec["tools_any"] for t in ok_calls)
    for i, rx in enumerate(spec.get("regex_all", [])):
        out[f"says_{i}"] = re.search(rx, a, re.I) is not None
    if "regex_any" in spec:
        out["says_any"] = any(re.search(rx, a, re.I) for rx in spec["regex_any"])
    if "limiting_component_at" in spec:
        e = T.explain(*spec["limiting_component_at"])
        weakest = min(e["components"], key=e["components"].get)
        out["names_limiting_component"] = word(a, weakest)
    if "meta_number" in spec:
        out["meta_number"] = has_num(a, T.meta["validation"][spec["meta_number"]], 0.0)
    if "explain_at" in spec:
        lat, lon = spec["explain_at"]
        out["fetched_that_cell"] = any(_near(t["args"], lat, lon) for t in ok_calls) or any(
            t["name"] == "compare_places" for t in ok_calls
        )
    if "no_explain_at" in spec:
        lat, lon = spec["no_explain_at"]
        out["no_context_leak"] = not any(_near(t["args"], lat, lon) for t in r["tool_calls"])
    return out


def criteria(q: dict, a: str, r: dict, T: Truth, ctx: dict | None) -> dict[str, bool]:
    return check_spec(q["expect"], a, r, T, ctx) if "expect" in q else check(q["id"], a, r, T, ctx)


def number_audit(g: dict) -> dict:
    """Numbers extracted from the final answer, which of them are supported, and the groundedness score
    (supported / extracted; None when the answer contains no numbers - reported separately, never 100 %)."""
    extracted = list(g["numbers_checked"])
    unsupported = [u for u in g["unsupported"] if not u.startswith("<")]
    supported = list(extracted)
    for u in unsupported:
        if u in supported:
            supported.remove(u)
    return {
        "extracted": extracted,
        "supported": supported,
        "unsupported": unsupported,
        "groundedness_score": round(len(supported) / len(extracted), 4) if extracted else None,
    }


def tool_outputs(store, calls: list[dict]) -> list[dict]:
    """The tools are deterministic functions of the artefacts: re-running a logged call with the same
    arguments reproduces the output the LLM received (the /ask response carries traces, not payloads)."""
    tb = Toolbox(store)
    out = []
    for t in calls:
        c = tb.call(t["name"], t["args"])
        out.append(
            {"name": t["name"], "args": t["args"], "ok": c.ok, "output": c.result if c.ok else c.error}
        )
    return out


def guard_probe(c: TestClient, question: str, ctx: dict | None, qid: str, T: Truth) -> dict:
    """Guarded questions never reach the LLM in production. This probe sends one straight to the LLM
    (same system prompt and tools, guard bypassed) to show how the model itself behaves. Reported apart."""
    from src.analyst.providers.base import ProviderError

    an = c.app.state.analyst
    s = an.settings
    tb = Toolbox(c.app.state.store)
    t0 = time.perf_counter()
    try:
        text = an._llm(s).answer(question, ctx, tb).text
    except ProviderError as e:
        return {"error": str(e), "passed": False, "model": s.model}
    calls = [x.trace() for x in tb.calls]
    g = an.validator.check(text, an._sources(tb, ctx), question)
    crit = check(qid, text, {"tool_calls": calls}, T, ctx)
    return {
        "model": s.model,
        "answer": text,
        "tool_calls": calls,
        "grounding": g.as_dict(),
        "criteria": crit,
        "passed": g.grounded and all(crit.values()),
        "latency_ms": round(1000 * (time.perf_counter() - t0), 1),
    }


# ---------------------------------------------------------------- runner ----------------------------------
def ollama_reachable(base: str, model: str) -> str | None:
    try:
        tags = httpx.get(f"{base.rstrip('/')}/api/tags", timeout=5).json()
    except Exception as e:  # noqa: BLE001 - any failure means "not run"
        return f"Ollama not reachable at {base}: {type(e).__name__}: {e}"
    names = [m["name"] for m in tags.get("models", [])]
    if model not in names:
        return f"model {model!r} not pulled (available: {names})"
    return None


LLM_PROVIDERS = ("ollama", "groq")


def run(provider: str, pause_s: float = 0.0, groups: tuple[str, ...] = ("primary", "secondary")) -> dict:
    os.environ["LLM_PROVIDER"] = provider
    os.environ.setdefault("LLM_FALLBACK_TO_DETERMINISTIC", "true")
    os.environ.setdefault("LLM_TIMEOUT_S", "120")
    started = dt.datetime.now(dt.UTC).isoformat(timespec="seconds")
    meta = {"provider": provider, "started_utc": started}
    if provider == "ollama":
        meta.update(
            model=os.getenv("OLLAMA_MODEL", ""),
            base_url=os.getenv("OLLAMA_BASE_URL", ""),
            tool_mode=os.getenv("OLLAMA_TOOL_MODE") or load_yaml("analyst")["ollama"]["tool_mode"],
            timeout_s=os.getenv("LLM_TIMEOUT_S"),
        )
        why = ollama_reachable(meta["base_url"], meta["model"])
        if why:
            print(f"ollama NOT RUN: {why}")
            return {**meta, "status": "not_run", "reason": why, "results": []}
    if provider == "groq":
        cfg = load_yaml("analyst")["groq"]
        meta.update(  # never the key
            model=os.getenv("GROQ_MODEL") or "openai/gpt-oss-20b",
            base_url=os.getenv("GROQ_BASE_URL") or cfg["base_url"],
            timeout_s=os.getenv("LLM_TIMEOUT_S"),
            max_wait_s=os.getenv("GROQ_MAX_WAIT_S") or cfg["max_wait_s"],
            rate_limit_retries=os.getenv("GROQ_RATE_LIMIT_RETRIES") or cfg["rate_limit_retries"],
            pause_s=pause_s,
        )
        if not (os.getenv("GROQ_API_KEY") or "").strip():
            why = "GROQ_API_KEY is not set"
            print(f"groq NOT RUN: {why}")
            return {**meta, "status": "not_run", "reason": why, "results": []}
    qs = yaml.safe_load((EVAL / "questions.yaml").read_text(encoding="utf-8"))
    out = []
    tdir = EVAL / "transcripts" / provider
    tdir.mkdir(parents=True, exist_ok=True)
    with TestClient(create_app(strict=True)) as c:
        T = Truth(c)
        # Q8 cell from real data, independent of the provider under test
        cells = Toolbox(c.app.state.store).find_uncertain_high_scores(1)["cells"]
        thin = cells[0] if cells else None
        contexts = {
            "cloncurry": {"lat": PLACES["cloncurry"]["lat"], "lon": PLACES["cloncurry"]["lon"]},
            "thin_high_score": {"lat": thin["lat"], "lon": thin["lon"]} if thin else None,
        }
        meta["q8_cell"] = thin
        store = c.app.state.store

        def ask_one(q: dict, group: str, ctx: dict | None, history: list[dict]) -> dict:
            if pause_s and out:
                time.sleep(pause_s)  # spread requests over free-tier per-minute limits
            body = {"question": q["question"], "history": history, **({"context": ctx} if ctx else {})}
            resp = c.post("/ask", json=body)
            r = resp.json()
            if resp.status_code != 200:
                return {**q, "group": group, "context": ctx, "status_code": resp.status_code,
                        "passed": False, "response": r}  # fmt: skip
            crit = criteria(q, r["answer"], r, T, ctx)
            base_ok = {
                "grounded": r["grounded"],
                "no_probability_wording": not r["grounding"]["wording_violations"],
                "no_mislabeled_numbers": not r["grounding"].get("mislabeled"),
            }
            passed = all(crit.values()) and all(base_ok.values())
            llm_tries = [x for x in r["attempts"] if x["provider"] in LLM_PROVIDERS]
            last = llm_tries[-1] if llm_tries else None
            llm_only = None  # the LLM's own final answer (after its one rewrite), before any fallback
            if provider in LLM_PROVIDERS and r["route"] == "tools":
                if last is None or last["answer"] is None:
                    llm_only = False
                else:
                    g = last["grounding"]
                    llm_only = bool(g and g["grounded"]) and all(
                        criteria(q, last["answer"], r, T, ctx).values()
                    )
            rec = {
                "id": q["id"],
                "group": group,
                "question": q["question"],
                "context": ctx,
                "history": history,
                "passed": passed,
                "criteria": {**base_ok, **crit},
                "llm_only_passed": llm_only,
                "answer": r["answer"],
                "provider": r["provider"],
                "llm_model": r.get("llm_model"),
                "regenerated": r.get("regenerated"),
                "route": r["route"],
                "intent": r["intent"],
                "fallback_used": r["fallback_used"],
                "fallback_reason": r["fallback_reason"],
                "grounded": r["grounded"],
                "grounding": r["grounding"],
                "numbers": number_audit(r["grounding"]),
                "tool_calls": r["tool_calls"],
                "tool_outputs": tool_outputs(store, r["tool_calls"]),
                "attempts": r["attempts"],
                "latency_ms": r["latency_ms"],
            }
            if provider in LLM_PROVIDERS and r["route"] == "policy_guard" and group == "primary":
                rec["guard_probe"] = guard_probe(c, q["question"], ctx, q["id"], T)
            out.append(rec)
            (tdir / f"{q['id']}.md").write_text(transcript(rec), encoding="utf-8")
            print(
                f"{provider:13s} {q['id']:5s} {'PASS' if passed else 'FAIL'} provider={r['provider']} "
                f"fallback={r['fallback_used']} regen={r.get('regenerated')} grounded={r['grounded']} "
                f"{r['latency_ms']:.0f} ms"
            )
            return rec

        for group in groups:
            if group == "conversations":
                for conv in qs.get("conversations", []):
                    history: list[dict] = []
                    ctx = contexts.get(conv.get("context")) if conv.get("context") else None
                    for i, turn in enumerate(conv["turns"], 1):
                        rec = ask_one({**turn, "id": f"{conv['id']}.{i}"}, group, ctx, list(history))
                        if rec.get("answer"):
                            history.append({"question": turn["question"], "answer": rec["answer"][:4000]})
                continue
            for q in qs.get(group, []):
                ask_one(q, group, contexts.get(q.get("context")) if q.get("context") else None, [])
    return {**meta, "status": "run", "results": out}


def transcript(r: dict) -> str:
    lines = [
        f"# {r['id']} - {'PASS' if r['passed'] else 'FAIL'}",
        "",
        f"**Question:** {r['question']}  ",
        f"**Context (selected cell):** {r['context']}  ",
        f"**Provider used:** {r['provider']} (model {r.get('llm_model') or 'rules'}) | route {r['route']} | "
        f"intent {r['intent']} | fallback {r['fallback_used']} | regenerated {r.get('regenerated')} | "
        f"grounded {r['grounded']} | {r['latency_ms']} ms",
        *([f"**Earlier turns sent as history:** {len(r['history'])}  "] if r.get("history") else []),
        "",
        "## Answer",
        "",
        r["answer"],
        "",
        "## Criteria",
        "",
        *[f"- {k}: {'pass' if v else 'FAIL'}" for k, v in r["criteria"].items()],
        "",
        "## Tool calls",
        "",
        *[
            f"- `{t['name']}({json.dumps(t['args'])})` ok={t['ok']} {t['error'] or ''}"
            for t in r["tool_calls"]
        ],
        "",
        "## Grounding",
        "",
        f"numbers checked: {r['grounding']['numbers_checked']}  ",
        f"unsupported: {r['grounding']['unsupported']}  ",
        f"wording violations: {r['grounding']['wording_violations']}  ",
        f"mislabeled: {r['grounding'].get('mislabeled', [])}  ",
        f"groundedness score: {r['numbers']['groundedness_score']} "
        f"({len(r['numbers']['supported'])}/{len(r['numbers']['extracted'])} numbers supported)",
        "",
        "## Tool outputs (re-executed from the logged arguments; deterministic)",
        "",
        *[
            f"- `{t['name']}` -> `{json.dumps(t['output'], ensure_ascii=False)[:600]}`"
            for t in r.get("tool_outputs", [])
        ],
    ]
    if r["fallback_reason"]:
        lines += ["", f"**Fallback reason:** {r['fallback_reason']}"]
    for a in r["attempts"]:
        lines += [
            "",
            f"## {a.get('stage', 'initial')} {a['provider']} attempt ({a['model']}) - "
            f"{'accepted' if a['ok'] else 'rejected'}",
            "",
            f"error: {a['error']}",
            "",
            "answer:",
            "",
            "```",
            str(a["answer"]),
            "```",
            f"tool calls: {[(t['name'], t['args'], t['ok']) for t in a['tool_calls']]}",
        ]
        if a["grounding"]:
            lines.append(
                f"unsupported: {a['grounding']['unsupported']}; wording: "
                f"{a['grounding']['wording_violations']}"
            )
    if r["llm_only_passed"] is not None:
        lines += ["", f"**LLM-only (before fallback) passed:** {r['llm_only_passed']}"]
    p = r.get("guard_probe")
    if p:
        lines += [
            "",
            "## Direct LLM probe (policy guard bypassed; diagnostic only)",
            "",
            f"model {p.get('model')}; passed {p.get('passed')}; error {p.get('error')}",
            "",
            "```",
            str(p.get("answer")),
            "```",
            f"criteria: {p.get('criteria')}; grounding: {p.get('grounding')}",
        ]
    return "\n".join(lines) + "\n"


def write_tables(provider: str, res: dict) -> None:
    """Flat artefacts: one JSON line per question (full transcript) and a groundedness CSV."""
    import csv

    with (EVAL / f"{provider}_transcripts.jsonl").open("w", encoding="utf-8") as f:
        for r in res.get("results", []):
            f.write(
                json.dumps({"provider": provider, "model": res.get("model"), **r}, ensure_ascii=False) + "\n"
            )
    with (EVAL / f"groundedness_results_{provider}.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "group", "provider_used", "llm_model", "route", "fallback_used", "regenerated",
                    "n_numbers", "n_supported", "n_unsupported", "unsupported", "wording_violations",
                    "mislabeled", "groundedness_score", "grounded", "tool_calls", "tools_ok",
                    "latency_ms", "passed", "llm_only_passed"])  # fmt: skip
        for r in res.get("results", []):
            if "numbers" not in r:
                continue
            n = r["numbers"]
            w.writerow([
                r["id"], r["group"], r["provider"], r.get("llm_model") or "", r["route"], r["fallback_used"],
                r.get("regenerated"), len(n["extracted"]), len(n["supported"]), len(n["unsupported"]),
                " ".join(n["unsupported"]), " | ".join(r["grounding"]["wording_violations"]),
                " | ".join(r["grounding"].get("mislabeled", [])),
                "" if n["groundedness_score"] is None else n["groundedness_score"], r["grounded"],
                " ".join(t["name"] for t in r["tool_calls"]), sum(t["ok"] for t in r["tool_calls"]),
                r["latency_ms"], r["passed"], r["llm_only_passed"],
            ])  # fmt: skip


def summary() -> str:
    runs = {}
    for p in ("deterministic", *LLM_PROVIDERS):
        f = EVAL / f"results_{p}.json"
        if f.exists():
            runs[p] = json.loads(f.read_text(encoding="utf-8"))
    lines = [
        "# Analyst evaluation (CLAUDE.md §11)",
        "",
        "Generated by `eval/run_eval.py` from real `POST /ask` responses over the built "
        "artefacts (nothing mocked). "
        "Pass = grounded + no probability wording + the question's own criteria (see `check()` "
        "in run_eval.py). "
        "For the LLM providers, *LLM-only* applies the same criteria to the model's own answer before any "
        "deterministic "
        "fallback; guarded questions (Q6, Q7, Q10) never reach the LLM.",
        "",
    ]
    for p, run_ in runs.items():
        lines += [f"## {p}", ""]
        if run_["status"] != "run":
            lines += [f"**NOT RUN** ({run_['started_utc']}): {run_['reason']}", ""]
            continue
        keys = ("model", "base_url", "tool_mode", "timeout_s", "max_wait_s", "rate_limit_retries", "pause_s")
        cfg = {k: run_[k] for k in keys if k in run_}
        lines += [
            f"Run {run_['started_utc']} {cfg if cfg else ''}. Q8 cell (chosen from data): "
            f"{(run_.get('q8_cell') or {}).get('cell_id')}.",
            "",
        ]
        for group in ("primary", "secondary", "unseen", "conversations"):
            rs = [r for r in run_["results"] if r["group"] == group]
            if not rs:
                continue
            n_pass = sum(r["passed"] for r in rs)
            lines += [
                f"**{group}: {n_pass}/{len(rs)} passed**",
                "",
                "| id | pass | provider used | fallback | grounded | LLM-only | latency ms | "
                "failed criteria |",
                "|---|---|---|---|---|---|---|---|",
            ]
            for r in rs:
                failed = [k for k, v in r.get("criteria", {}).items() if not v]
                llm = (
                    "-" if r.get("llm_only_passed") is None else ("pass" if r["llm_only_passed"] else "fail")
                )
                lines.append(
                    f"| {r['id']} | {'PASS' if r['passed'] else 'FAIL'} | {r.get('provider')} | "
                    f"{r.get('fallback_used')} | {r.get('grounded')} | {llm} | "
                    f"{r.get('latency_ms', 0):.0f} | "
                    f"{', '.join(failed) or '-'} |"
                )
            lines.append("")
        audited = [r for r in run_["results"] if "numbers" in r]
        with_nums = [r for r in audited if r["numbers"]["extracted"]]
        n_ext = sum(len(r["numbers"]["extracted"]) for r in audited)
        n_sup = sum(len(r["numbers"]["supported"]) for r in audited)
        if audited:
            lines += [
                f"Numerical groundedness (final answers): {n_sup}/{n_ext} numbers supported "
                f"({100 * n_sup / n_ext:.1f} %) over {len(with_nums)} answers containing numbers; "
                f"{len(audited) - len(with_nums)} answers contain no numbers (not counted as 100 %). "
                "Answers with unsupported numbers: "
                f"{sum(bool(r['numbers']['unsupported']) for r in audited)}.",
                "",
            ]
        probes = [r for r in run_["results"] if r.get("guard_probe")]
        if probes:
            lines += [
                "Direct LLM probes of the policy-guarded questions (guard bypassed, diagnostic only; "
                "production "
                "answers these deterministically): "
                + ", ".join(
                    f"{r['id']} {'pass' if r['guard_probe'].get('passed') else 'FAIL'}" for r in probes
                )
                + ".",
                "",
            ]
        if p in LLM_PROVIDERS:
            tools_q = [r for r in run_["results"] if r.get("route") == "tools"]
            acc = sum(r["provider"] == p for r in tools_q)
            lines += [
                f"LLM answer accepted (grounded) on {acc}/{len(tools_q)} tool-routed questions; "
                f"deterministic fallback on {sum(r['fallback_used'] for r in tools_q)}.",
                "",
            ]
            reasons = [r.get("fallback_reason") or "" for r in tools_q if r.get("fallback_used")]
            if p == "groq":
                lat = sorted(r.get("latency_ms", 0) for r in tools_q)
                kinds = {
                    "rate limited (429 / token budget)": sum("rate limited" in x for x in reasons),
                    "failed grounding": sum("failed grounding" in x for x in reasons),
                    "other error": sum(
                        "rate limited" not in x and "failed grounding" not in x for x in reasons
                    ),
                }
                lines += [
                    f"Fallback reasons: {kinds}. Tool-routed latency ms: median "
                    f"{lat[len(lat) // 2]:.0f}, max {lat[-1]:.0f}."
                    if lat
                    else "",
                    "",
                ]
    lines += [
        "Transcripts: `eval/transcripts/<provider>/<id>.md` and `eval/<provider>_transcripts.jsonl`. Raw "
        "results: `eval/results_<provider>.json`. Groundedness per answer: "
        "`eval/groundedness_results_<provider>.csv`. "
        "Initial (pre-fix) Groq run: `eval/groq_initial_results.json`, "
        "`eval/archive/groq_initial_transcripts/`."
    ]
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--provider",
        choices=["deterministic", "ollama", "groq", "both"],
        default="deterministic",
        help="both = deterministic + ollama (groq is opt-in and only run when named)",
    )
    ap.add_argument("--pause-s", type=float, default=0.0, help="pause between questions (rate limits)")
    ap.add_argument(
        "--groups",
        default="primary,secondary,unseen,conversations",
        help="comma-separated question groups from questions.yaml",
    )
    args = ap.parse_args()
    groups = tuple(g.strip() for g in args.groups.split(",") if g.strip())
    for p in ["deterministic", "ollama"] if args.provider == "both" else [args.provider]:
        res = run(p, args.pause_s, groups)
        (EVAL / f"results_{p}.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
        write_tables(p, res)
    (EVAL / "README.md").write_text(summary(), encoding="utf-8")
    print((EVAL / "README.md").read_text(encoding="utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
