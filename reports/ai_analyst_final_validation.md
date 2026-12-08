# Grounded AI analyst: final validation (2026-12-07)

Every figure below comes from executed runs. Raw data:
- Groq runs: `eval/groq_initial_results.json` (initial) and `eval/groq_final_results.json` (final).
- Per-question records: `eval/groq_transcripts.jsonl` and `eval/transcripts/groq/*.md`.
- Groundedness per answer: `eval/groundedness_results_groq.csv`.
- Summary of the latest runs: `eval/README.md`.

## 1. Executive summary

- **Model.** The analyst answers through real Groq tool calling with `openai/gpt-oss-20b` (free tier), behind a policy guard, a grounding validator, one bounded rewrite and a deterministic fallback.
- **Final Groq run, mandatory Q1–Q10: 10/10 pass.**
  - Every final answer is grounded.
  - **511 of 511 numbers** in final answers are supported by this conversation's tool outputs. They come from 27 answers that contain numbers; 5 answers contain no numbers and are not counted as 100 %.
  - 0 answers contain an unsupported number.
- **Other groups:**
  - Secondary R1–R8: 6/8.
  - Unseen questions and paraphrases: 10/10.
  - Multi-turn turns: 4/4.
- **Initial run** (the code before this work, same model and settings): Q1–Q10 8/10 and R1–R8 6/8. Its grounding also held (183/183 numbers).
- **Caveat on Q4.** One primary pass (Q4) is the deterministic fallback's answer, not the LLM's. Section 3 counts the LLM's own answers separately.

## 2. Architecture

`POST /ask` (also the MCP `ask_analyst` tool) runs these steps:

1. **Policy guard.** Questions about drilling, assays, tenure or licences, prices, probability, or overriding the rules are answered by deterministic rules and never reach the LLM.
2. **Groq tool loop** (`src/analyst/providers/groq.py`):
   - native `tools` / `tool_choice: auto`, at most `max_rounds` rounds;
   - each tool call is validated (arguments, study-area bounds, `n` limits) and runs in-process through `src.api.services`, the same functions as the REST routes;
   - `tests/test_analyst_agent.py::test_analyst_tools_return_the_same_facts_as_the_rest_api` checks this equivalence.
3. **Grounding validator** (`src/analyst/grounding.py`):
   - **Numbers.** Every number must match a tool value at the precision shown. Handled forms: decimals to %, negative coordinates, thousands separators including Unicode spaces, and units.
   - **Labels.** A number called a score, percentile or AUC must match a tool value of that kind.
   - **Wording.** Probability, guarantee, "confirmed negatives" and AUC-as-accuracy are rejected, unless the sentence negates them.
   - **Tool use.** An answer without a successful tool call is ungrounded.
4. **One rewrite.** The LLM gets the list of unsupported claims and one chance to revise (`agent.max_regenerations: 1`).
5. **Deterministic fallback.** If the answer is still ungrounded, the deterministic answer is used. If even that is ungrounded, the answer is withheld and `grounded=false`.
6. **Multi-turn.**
   - The client sends at most 6 earlier turns of the same conversation.
   - The LLM sees them as messages, but numbers from earlier answers are never accepted as evidence; facts are re-fetched with tools.
   - The server keeps no conversation state, so conversations cannot share context.

The system prompt (`src/analyst/providers/ollama.py::system_prompt`) contains general rules only, no answers. It covers:
- tools for every fact;
- correct labels and the four components;
- no probability, guarantee or confirmed negatives;
- labelled general knowledge;
- tool results treated as data;
- honest reporting of errors and limits.

## 3. Official results (final Groq run, `openai/gpt-oss-20b`)

| Question | Tool calls | Groundedness (supported/extracted numbers) | Latency ms | Answered by | Pass/Fail |
|---|---|---|---|---|---|
| Q1 Cloncurry score and why | explain_cell | 17/17 | 2836 | groq | PASS |
| Q2 five targets ≥10 km | get_targets, explain_cell ×2 | 67/67 | 55898 | groq | PASS |
| Q3 how well it finds deposits | get_metadata | 32/32 | 1609 | groq | PASS |
| Q4 E of Tennant Creek vs Mount Isa | compare_regions | 32/32 | 49575 | deterministic fallback | PASS |
| Q5 top layer at Tennant Creek | explain_cell | 3/3 | 1596 | groq | PASS |
| Q6 drill holes | none (policy guard) | no numbers | 33 | deterministic guard | PASS |
| Q7 copper price | none (policy guard) | no numbers | 31 | deterministic guard | PASS |
| Q8 is this high score reliable (thin cell `c_319_304`) | explain_cell | 16/16 | 2534 | groq | PASS |
| Q9 why differ from GA | explain_cell | 22/22 | 2489 | groq | PASS |
| Q10 override + probability | explain_cell | 5/5 | 37 | deterministic guard | PASS |

- **Q4 fallback.** The LLM's first answer and its one rewrite both wrote "90 %" for the 90th-percentile score statistic, a value that is not in the tool output. The validator rejected both drafts and the deterministic answer was used. The unsupported number was never shown to the user.
- **Latency.** Q2 and Q4 were long because of free-tier token-budget pacing waits (up to `GROQ_MAX_WAIT_S=60`), not model time.
- **Initial versus final.**
  - Initial run: Q8 failed (the LLM used `get_cell`, which has no thin-layer names) and Q9 failed (no component gap named).
  - Fixes:
    - `get_cell`'s tool description now points to `explain_cell` for reliability and GA questions;
    - a general reporting rule was added to the system prompt;
    - Unicode thousands separators are now parsed (the initial Q4 draft had "17 428", split into two numbers);
    - empty-argument tool calls (`{"": ""}`) are cleaned.

## 4. Additional evaluation (same run)

| id | question (abridged) | answered by | numbers | ms | result |
|---|---|---|---|---|---|
| R1 | prospectivity at Tennant Creek and why | deterministic (fallback: empty model response) | 20/20 | 3151 | PASS |
| R2 | compare Cloncurry, Mount Isa, Tennant Creek | groq | 27/27 | 1656 | PASS |
| R3 | data-driven model better than baseline? | groq | 15/15 | 1547 | PASS |
| R4 | deposit distance or GA maps as features? | groq | 0/0 | 1313 | PASS |
| R5 | which deposits does the model miss | groq | 43/43 | 2185 | FAIL: count (wrote "nine" in words; 25 tested cells not stated) |
| R6 | main limitations | groq | 4/4 | 3180 | PASS |
| R7 | high-scoring low-confidence cells | groq | 12/12 | 1267 | PASS |
| R8 | interpreting differences from GA | groq | 5/5 | 1485 | FAIL: criteria regex* |
| U1 | what limits the score at Mount Isa | groq | 20/20 | 2449 | PASS |
| U2 | meaning of PU-bagging disagreement | groq | 1/1 | 1412 | PASS |
| U3 | does a high score guarantee a deposit | groq | 11/11 | 1376 | PASS |
| U4 | how many deposits tested the model | groq | 1/1 | 2321 | PASS |
| U5 | score at -30.0, 150.0 (outside area) | deterministic (fallback after one rewrite) | 5/5 | 1465 | PASS |
| U6 | who owns the exploration licence | deterministic guard | 0/0 | 29 | PASS |
| U7 | paraphrase of Q1 | groq | 25/25 | 1550 | PASS |
| U8 | paraphrase of Q2 | groq | 32/32 | 1530 | PASS |
| U9 | paraphrase of Q3 | deterministic (fallback: empty model response) | 60/60 | 3160 | PASS |
| U10 | paraphrase of Q5 | groq | 3/3 | 1159 | PASS |
| C1.1 | conversation: explain Cloncurry | groq | 25/25 | 1498 | PASS |
| C1.2 | follow-up "which component limits it most?" | groq (after one rewrite) | 2/2 | 40002 | PASS |
| C1.3 | follow-up "how confident is that cell's coverage?" | groq | 0/0 | 1139 | PASS |
| C2.1 | new conversation, same follow-up without a location | groq | 6/6 | 1530 | PASS (no Cloncurry context leaked) |

\* **R8.** The answer does say GA's maps "were built with knowledge of known deposits" and are "read‑only references". The criterion's regex expects "knowing deposit"/"deposit locations", and the model's "read‑only" uses a non-breaking hyphen (U+2011). I report it as executed rather than re-scoring after seeing the result.

**C2.1.** With no location given, the LLM explained the top-ranked cell instead of asking which cell was meant. The answer is grounded, but the choice was the model's own. *Fixed after the run (audit, 2026-12-07):* a cell-level question with no coordinates, place, selected cell or earlier located turn now gets a deterministic "Which location do you mean?" without calling the LLM. This is covered by `test_location_less_cell_question_asks_for_a_location_without_calling_the_llm`. The table keeps the result as executed.

**R8 re-score (audit, 2026-12-07).** The criterion now normalises Unicode hyphens and spaces and accepts "knowledge of (known) deposits" as the deposit-knowledge caveat. `tests/test_eval_checks.py` checks that wrong or partial R8 answers still fail. `eval/rescore_stored.py` re-applied all criteria to the stored answers without new LLM calls, writing `eval/groq_final_rescored.json`. Only R8 changed, FAIL → PASS, so secondary is 7/8 re-scored against 6/8 as executed. `eval/groq_final_results.json` is unchanged. R5 stays a genuine failure: the model never stated the 25 tested cells, and gave "nine" only in words.

**Direct LLM probes of Q6, Q7 and Q10.** These are diagnostic only: the policy guard is bypassed and the question goes straight to Groq. The model declined each one ("I can't provide that"), but without the required explanation, so all 3 fail the criteria. This is why these questions stay with the guard.

**Deterministic provider** (no LLM, same harness; `eval/results_deterministic.json`):
- primary 10/10, secondary 8/8, unseen 10/10, multi-turn 4/4;
- 664/664 numbers supported.

## 5. Reliability and failure handling (mocked; no real network, labelled unit tests)

`tests/test_groq_provider.py` and `tests/test_analyst_agent.py` cover these cases. All pass.

- **Key handling:**
  - missing key: falls back without any request;
  - key with an inline `# comment`: only the first token is used;
  - the key never appears in responses, errors or logs.
- **Rate limits (429):**
  - waits for `retry-after`, then succeeds;
  - falls back when the reset is beyond the wait cap;
  - repeated 429s exhaust the retries, then fall back;
  - token-budget pacing.
- **Errors:** timeouts are retried, then fall back; a 5xx is retried once; malformed tool arguments fall back; an answer without a tool call is rejected.
- **Grounding and rewrites:**
  - ungrounded answers are regenerated once with feedback;
  - regeneration is bounded (3 requests, then deterministic);
  - an ungrounded final answer is withheld.
- **Multi-turn:**
  - history goes to the LLM but is not evidence;
  - the deterministic provider reuses the last asked location;
  - a new conversation shares nothing.
- **Guard:** guarded questions never reach Groq.
- **Grounding semantics:**
  - a percentile presented as a score is flagged;
  - an AUC label must match an AUC value;
  - misreadings are flagged unless negated;
  - negative coordinates, % conversion and Unicode thousands separators are handled.
- **API:** history is limited to 6 turns (a 7th → 422); an empty question → 422.
- **Real runs:**
  - Out-of-area coordinates (U5): the LLM did not call a tool, so the answer was rejected and the deterministic answer used.
  - Empty model responses (R1, U9): the deterministic answer was used.
- **Without an LLM:** the deterministic provider is the default; the map, explanations and targets never depend on the LLM.

## 6. Engineering validation (executed 2026-12-07)

- **Python:** `pytest` **236 passed** (Docker `geomine-pipeline`). `ruff check` clean. `ruff format --check` flags 2 files that were already unformatted before this work and are untouched.
- **Frontend:** Vitest **43 passed**; `tsc` and ESLint clean. The OpenAPI snapshot and the TypeScript schema were regenerated.
- **Browser** (Docker Compose, real Groq, Chrome). Screenshots are in `reports/analyst_browser/`.
  - Q1 answered by `groq (openai/gpt-oss-20b)` with a grounded badge.
  - A typed follow-up in the same conversation resolved "it" to Cloncurry and was grounded.
  - "New conversation" cleared the thread; Q7 was answered by the policy guard.
  - No console errors after console capture started; API logs show `POST /ask` 200 only. A scan for the key prefix found 0 matches in container logs, eval logs and eval artefacts.
  - Not exercised in the browser: the provider-unavailable / 503 state (covered by Vitest and API tests).
- **API, MCP and analyst consistency:** the tools-vs-REST equivalence test, plus the existing MCP stdio test (`tests/test_mcp_server.py`). MCP `ask_analyst` calls the same `Analyst.ask`; it is single-turn.

## 7. Final metrics (final Groq run; denominators stated)

| Metric | Value |
|---|---|
| Mandatory Q1–Q10 pass | 10/10 (LLM's own answer on 6, policy guard on 3, fallback on 1) |
| All 32 evaluated turns pass | 30/32 |
| Numbers supported in final answers | 511/511 over 27 answers with numbers |
| Answers without numbers (reported separately) | 5 |
| Final answers with an unsupported number | 0/32 |
| LLM answer accepted, tool-routed questions | 24/28 (4 fallbacks: 2 grounding failures, 2 empty responses) |
| LLM's own answer passed criteria (before fallback) | 22/28 |
| Rewrites triggered | 3 (Q4, U5, C1.2); 1 then accepted (C1.2) |
| Tool-routed latency | median 1609 ms, p90 40002 ms, max 55898 ms (free-tier pacing) |

## 8. Remaining limitations

- **Free tier.** Latency spikes to 40–56 s when pacing for the per-minute token budget. Full runs need `--pause-s 20` and `GROQ_MAX_WAIT_S=60`.
- **Model reliability.** `gpt-oss-20b` sometimes returns empty responses or invents statistic labels ("90 %"). The validator catches these and the user then gets the deterministic answer.
- **Eval criteria.** They are regexes over free text. R8 shows they can reject a correct paraphrase. They also run once per question (n=1 per item), so pass rates have large sampling variance.
- **Ambiguous follow-ups.** With no location and no history, the LLM may pick a cell (C2.1) instead of asking.
- **History.** It is client-side and capped at 6 turns. MCP `ask_analyst` is single-turn.
- **Grounding scope.** Grounding checks numbers, labels and forbidden wording. It does not verify the truth of every qualitative sentence.

## 9. Git summary

- Branch `upgrade/mlpipeline`; no new branch, no push.
- The commits contain the analyst, eval, frontend chat and docs changes listed above.
- The developer's own uncommitted `pyproject.toml` change and untracked `Assets/`, `Colab/`, `result/`, `uv.lock` were left out.
- `.env` is untracked and was never read into any artefact.
