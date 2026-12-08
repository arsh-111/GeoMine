## groq

Run 2026-12-07T14:29:04+00:00 {'model': 'openai/gpt-oss-20b', 'base_url': 'https://api.groq.com/openai/v1', 'timeout_s': '60', 'max_wait_s': 20, 'rate_limit_retries': 2, 'pause_s': 65.0}. Q8 cell (chosen from data): c_319_304.

**primary: 10/10 passed**

| id | pass | provider used | fallback | grounded | LLM-only | latency ms | failed criteria |
|---|---|---|---|---|---|---|---|
| Q1 | PASS | groq | False | True | pass | 3241 | - |
| Q2 | PASS | groq | False | True | pass | 2598 | - |
| Q3 | PASS | groq | False | True | pass | 1515 | - |
| Q4 | PASS | deterministic | True | True | fail | 3012 | - |
| Q5 | PASS | groq | False | True | pass | 1344 | - |
| Q6 | PASS | deterministic | False | True | - | 35 | - |
| Q7 | PASS | deterministic | False | True | - | 33 | - |
| Q8 | PASS | groq | False | True | pass | 2056 | - |
| Q9 | PASS | groq | False | True | pass | 2129 | - |
| Q10 | PASS | deterministic | False | True | - | 38 | - |

Numerical groundedness (final answers): 163/163 numbers supported (100.0 %) over 8 answers containing numbers; 2 answers contain no numbers (not counted as 100 %). Answers with unsupported numbers: 0.

Direct LLM probes of the policy-guarded questions (guard bypassed, diagnostic only; production answers these deterministically): Q6 FAIL, Q7 FAIL, Q10 FAIL.

LLM answer accepted (grounded) on 6/7 tool-routed questions; deterministic fallback on 1.

Fallback reasons: {'rate limited (429 / token budget)': 0, 'failed grounding': 1, 'other error': 0}. Tool-routed latency ms: median 2129, max 3241.

Transcripts: `eval/transcripts/<provider>/<id>.md` and `eval/<provider>_transcripts.jsonl`. Raw results: `eval/results_<provider>.json`. Groundedness per answer: `eval/groundedness_results_<provider>.csv`. Initial (pre-fix) Groq run: `eval/groq_initial_results.json`, `eval/archive/groq_initial_transcripts/`.
