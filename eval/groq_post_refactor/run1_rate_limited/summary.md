## groq

Run 2026-12-07T14:27:34+00:00 {'model': 'openai/gpt-oss-20b', 'base_url': 'https://api.groq.com/openai/v1', 'timeout_s': '60', 'max_wait_s': 20, 'rate_limit_retries': 2, 'pause_s': 5.0}. Q8 cell (chosen from data): c_319_304.

**primary: 10/10 passed**

| id | pass | provider used | fallback | grounded | LLM-only | latency ms | failed criteria |
|---|---|---|---|---|---|---|---|
| Q1 | PASS | groq | False | True | pass | 1938 | - |
| Q2 | PASS | deterministic | True | True | fail | 1498 | - |
| Q3 | PASS | deterministic | True | True | fail | 584 | - |
| Q4 | PASS | deterministic | True | True | fail | 702 | - |
| Q5 | PASS | deterministic | True | True | fail | 546 | - |
| Q6 | PASS | deterministic | False | True | - | 33 | - |
| Q7 | PASS | deterministic | False | True | - | 33 | - |
| Q8 | PASS | deterministic | True | True | fail | 1646 | - |
| Q9 | PASS | deterministic | True | True | fail | 6581 | - |
| Q10 | PASS | deterministic | False | True | - | 36 | - |

Numerical groundedness (final answers): 184/184 numbers supported (100.0 %) over 8 answers containing numbers; 2 answers contain no numbers (not counted as 100 %). Answers with unsupported numbers: 0.

Direct LLM probes of the policy-guarded questions (guard bypassed, diagnostic only; production answers these deterministically): Q6 FAIL, Q7 FAIL, Q10 FAIL.

LLM answer accepted (grounded) on 1/7 tool-routed questions; deterministic fallback on 6.

Fallback reasons: {'rate limited (429 / token budget)': 6, 'failed grounding': 0, 'other error': 0}. Tool-routed latency ms: median 1498, max 6581.

Transcripts: `eval/transcripts/<provider>/<id>.md` and `eval/<provider>_transcripts.jsonl`. Raw results: `eval/results_<provider>.json`. Groundedness per answer: `eval/groundedness_results_<provider>.csv`. Initial (pre-fix) Groq run: `eval/groq_initial_results.json`, `eval/archive/groq_initial_transcripts/`.
