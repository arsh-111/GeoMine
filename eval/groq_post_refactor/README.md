# Groq re-run after the `Analyst.ask` refactor (2026-12-07)

These are the ten official acceptance questions (Q1–Q10), run with the real Groq provider (`openai/gpt-oss-20b`) after `Analyst.ask` was split into named steps (commit "Refactor: split Analyst.ask…"). They are kept apart from the earlier Groq results in `eval/`, which are unchanged.

Command: `python eval/run_eval.py --provider groq --groups primary --pause-s <s>`, run in Docker with the untracked `.env`. Outputs were written to a scratch copy of `eval/` and the Q1–Q10 files were copied here.

| Run | Folder | Pause | Result | LLM answer accepted | Fallbacks |
|---|---|---|---|---|---|
| Paced run (main result) | `.` | 65 s | **10/10 passed**, 163/163 numbers supported | 6 of 7 tool-routed questions | Q4 failed grounding, so the deterministic answer was shown |
| Rate-limited run | `run1_rate_limited/` | 5 s | **10/10 passed**, 184/184 numbers supported | 1 of 7 | 6 × Groq per-minute token budget (HTTP 429, reset > `GROQ_MAX_WAIT_S`), so the deterministic answer was shown |

- The first run shows the refactored rate-limit fallback path working.
- The second run waits out the per-minute token budget, so it exercises the LLM tool loop itself.
- Q6, Q7 and Q10 are policy-guarded and are always answered deterministically.

Files in each folder: `summary.md` (the eval summary section), `results_groq.json`, `groundedness_results_groq.csv`, `groq_transcripts.jsonl`, `transcripts/Q*.md`.
