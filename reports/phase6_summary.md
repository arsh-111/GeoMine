# Phase 6 summary — Grounded analyst, `POST /ask`, UI wiring, 10-question eval

Branch `phase6-grounded-analyst` (from `phase5-map-ui`). Status words follow CLAUDE.md rule 10.

## Design (implemented)

| Part | Detail |
|---|---|
| Tools (`src/analyst/tools.py`) | `explain_cell`, `get_cell`, `get_targets`, `get_metadata`, `compare_regions`, `compare_places`, `get_failure_cases`, `find_uncertain_high_scores`, `get_policy_notes`. In-process calls to `src/api/services.py` with the API's argument limits; no network, DB or raw queries. Bad arguments return an error to the model, never an exception. |
| Policy guard (`router.py`) | Instruction override, probability, prices/markets and unavailable data (drilling, assays, tenure, resources) are answered by fixed deterministic templates whatever `LLM_PROVIDER` is (Q6, Q7, Q10 never reach an LLM). |
| Deterministic provider | Rule-based intent router + templates that print only numbers from tool payloads at payload precision. Default; zero setup. |
| Ollama provider | `/api/chat`, `LLM_TIMEOUT_S`, `LLM_MAX_RETRIES` retries on timeouts/5xx, max 4 tool rounds. `OLLAMA_TOOL_MODE=prompt` (default) or `native`. |
| Grounding (`grounding.py`) | Every number in the answer must match a tool output number (incl. numbers inside tool text), the question, or a configured constant, within the precision shown (72 % ↔ 0.72; signs ignored). Identifiers (cell ids, layer codes, EPSG, hashes) are skipped. Probability wording flagged unless negated in the same sentence. An LLM answer with **no successful tool call** is ungrounded. |
| Service (`service.py`) | guard → provider → validator → deterministic fallback (`LLM_FALLBACK_TO_DETERMINISTIC`; off → HTTP 503). Rejected LLM attempts are returned in `attempts` with their grounding result. |
| API | `POST /ask` (`AskRequest{question, context?}` → `AskResponse{answer, provider, requested_provider, fallback_used, fallback_reason, route, intent, grounded, grounding, tool_calls, citations, attempts, model_version, latency_ms}`); 422 for empty/long questions or out-of-area context, 503 without artefacts. New artefact `data/outputs/failure_cases.json` (written by the failure-analysis step). |
| UI | AskPanel: 10 acceptance-question chips, free text, grounded/UNGROUNDED, provider, policy-guard and fallback badges, deterministic-mode note, tool trace, cited cells that fly the map and open the explanation. "This cell" = selected cell. |
| Compose | API gets `LLM_*`/`OLLAMA_*`; `OLLAMA_BASE_URL` defaults to `http://host.docker.internal:11434` (host Ollama); optional `--profile ollama` container. Plain `docker compose up` stays deterministic. |

## Ollama on this laptop (executed, measured)

- Model: `qwen2.5:1.5b` (only local model; no larger model pulled, per decision). Ollama 0.40.19.
- **Native tool calling failed:** 3/3 probes returned empty messages; the raw completion shows the model emitted a correct
  `<tool_call>` that the server-side parser dropped. **Prompt mode** returned the same calls intact → default `prompt`.
- Latency: 2–60 s per question on CPU (tool-routed); guarded questions < 0.1 s.

## Eval (`eval/README.md`; real `POST /ask` responses, nothing mocked)

| Run | Primary (Q1–Q10) | Secondary (R1–R8) | LLM answer accepted |
|---|---|---|---|
| deterministic | **10/10** | **8/8** | n/a |
| ollama run 1 (before tool-call rule; archived in `eval/archive/`) | 7/10 | 5/8 | 10/15 accepted, of which 6 had no successful tool call; only 4 (Q2, Q4, R2, R7) met their criteria |
| ollama run 2 (current) | **10/10** final answers | **8/8** | **4/15** (Q2, Q4, R2, R7); 11 deterministic fallbacks |

Honest reading: the *system* passes every question in ollama mode, but mostly because the grounding validator rejects
the 1.5B model's answers and the deterministic provider answers instead. The model's own answer passed the criteria on
4 of 15 tool-routed questions. Rejection reasons in run 2: no tool call (Q5, Q9, R4, R6, R8; Q8 called the wrong tool,
which failed), invented numbers (Q1, R1: 85/95/99), and **fabricated tool responses** written by the model itself after
a call (Q3, R3, R5 — rejected as malformed). Run 1 showed why the no-tool-call rule is needed: 6 accepted answers used no tool output, some
inventing content ("TOLO layer"; GA's map "based on drilling data").

Q8 used the real highest-scoring reduced-confidence cell, `c_319_304` (score 76.0, p96.9, low confidence, thin S6, D3, P4).
An eval check bug found and fixed: R4 required the exact word "deposit" ("deposits" failed). `tests/test_eval_checks.py`
proves the criteria fail wrong answers.

## Checks executed (actual outcomes)

| Check | Result |
|---|---|
| `pytest -q` (Docker `geomine-pipeline`) | **174 passed** (new: grounding, router, providers [mocked Ollama, labelled], `/ask`, eval checks) |
| `ruff check src scripts tests eval` | passed |
| Frontend `typecheck` / `lint` / `test` / `build` | passed / passed / **31 passed** / passed |
| `docker compose up --build` (UI on 8081; 8080 held by an unrelated container) | API healthy; `POST /api/ask` via nginx grounded |
| Compose API with `LLM_PROVIDER=ollama` → host Ollama via `host.docker.internal` | Q2 answered by ollama, grounded, `get_targets`, 58 s |
| Browser (headless Chrome via DevTools; extension not connected) | Q2 chip → 5 citations → click flew to target 1 and explained `c_297_77`; Q8 chip lists uncertain cells; no console errors (`reports/figures/phase6/`) |

## Known issues / limitations

- `qwen2.5:1.5b` is too small for reliable tool use: 11/15 answers needed the fallback; it fabricates tool output.
  A larger local model (e.g. a 7B instruct model, ~5 GB) is the obvious next experiment, not done (no pull without approval).
- Memory: one Ollama eval run was killed by Claude Code under memory pressure (≈2.5 GB free on 16 GB with the model
  loaded); re-run sequentially succeeded.
- The deterministic router is keyword-based: unseen phrasings may get the "help" or "which location?" reply.
- Grounding ignores signs (a wrong hemisphere would pass) and whitelists integers ≤ 10.
- Ollama answers can take up to a minute on CPU; nginx `/api` timeout is 120 s.
