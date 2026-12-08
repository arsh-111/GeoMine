"""Re-apply the current eval criteria to the STORED final Groq answers (no LLM calls).

Written after the R8 criterion fix (Unicode hyphen normalisation + the "knowledge of deposits" paraphrase,
2026-12-07). ``eval/groq_final_results.json`` is left untouched; output: ``eval/groq_final_rescored.json``.
Usage: python eval/rescore_stored.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import yaml
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import run_eval as E  # noqa: E402

from src.api.main import create_app  # noqa: E402

EVAL = Path(__file__).resolve().parent


def main() -> int:
    d = json.loads((EVAL / "groq_final_results.json").read_text(encoding="utf-8"))
    spec = yaml.safe_load((EVAL / "questions.yaml").read_text(encoding="utf-8"))
    qs = {q["id"]: q for g in ("primary", "secondary", "unseen") for q in spec[g]}
    for c in spec["conversations"]:
        for i, t in enumerate(c["turns"], 1):
            qs[f"{c['id']}.{i}"] = {**t, "id": f"{c['id']}.{i}"}
    out = []
    with TestClient(create_app(strict=True)) as c:
        T = E.Truth(c)
        for r in d["results"]:
            crit = E.criteria(qs[r["id"]], r["answer"], r, T, r["context"])
            keys = ("grounded", "no_probability_wording", "no_mislabeled_numbers")
            base = {k: r["criteria"][k] for k in keys}
            passed = all(crit.values()) and all(base.values())
            if passed != r["passed"]:
                print("changed", r["id"], r["passed"], "->", passed)
            out.append(
                {
                    "id": r["id"],
                    "group": r["group"],
                    "original_passed": r["passed"],
                    "rescored_passed": passed,
                    "criteria": {**base, **crit},
                }
            )
    note = (
        "stored answers re-scored after the R8 criterion fix (Unicode hyphen normalisation + "
        "'knowledge of deposits' paraphrase); no new LLM calls"
    )
    res = {"source": "eval/groq_final_results.json", "note": note, "results": out}
    (EVAL / "groq_final_rescored.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    for g in ("primary", "secondary", "unseen", "conversations"):
        rs = [x for x in out if x["group"] == g]
        print(g, sum(x["rescored_passed"] for x in rs), "/", len(rs))
    return 0


if __name__ == "__main__":
    sys.exit(main())
