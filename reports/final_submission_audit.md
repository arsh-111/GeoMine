# Final submission-readiness audit (2026-12-07, branch `upgrade/mlpipeline`)

**Status:** PASS = verified in this audit with the evidence shown. FAIL = checked and not met. NOT VERIFIED = cannot be checked from the repository or by the agent. Every command was executed on 2026-12-07, in Docker unless stated.

**Verdict (updated after the optimisation cycle, `reports/final_optimization_and_cleanup.md`): TECHNICALLY READY FOR SUBMISSION. Not yet ready for final submission.**

| Readiness | Status |
|---|---|
| Technical | **Ready.** The pipeline measured 21.0 and 24.9 min in two valid clean runs, under 30 min. 240 tests, ruff, Vitest, typecheck and ESLint pass. Docker Compose, API, UI and analyst were verified. |
| Scientific | **Ready.** Outputs are equivalent to the previous build: metrics, curves, predictions, explanations, targets, model selection and overlays are byte-identical. Out-of-fold log-odds differ by ≤2.6e-7. Leakage rules 1–4 are tested. |
| Documentation | **Ready.** README, REPORT (≤4 pages, unchanged), codebase walkthrough, optimisation report and eval records are up to date. |
| Final submission | **Not ready.** Two items only the developer can provide: the hours in `AI_USAGE.md`, and the demo video, which is not in the repository. |

## 1. Requirements

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 1 | Ambiguous analyst follow-up asks for a location | **PASS** (fixed) | `Analyst.ask` sends cell-level questions with no coordinates, place, selected cell or located earlier turn to the deterministic "Which location do you mean?" answer, without calling the LLM. Test: `test_location_less_cell_question_asks_for_a_location_without_calling_the_llm`. Deterministic eval C2.1 passes. The recorded Groq run still shows the pre-fix C2.1 behaviour (results preserved). |
| 2 | R5 / R8 investigated; originals preserved | **PASS** | R8 was a criterion false negative: U+2011 hyphen in "read‑only", plus the paraphrase "knowledge of known deposits". The fix normalises Unicode hyphens and spaces and accepts that paraphrase. `test_r8_criteria_accept_unicode_hyphens_and_paraphrase_but_not_wrong_answers` shows wrong or partial answers still fail. Re-score of stored answers (`eval/rescore_stored.py` → `eval/groq_final_rescored.json`): only R8 changes, secondary 6/8 → 7/8. `eval/groq_final_results.json` is unchanged. R5 is a genuine model failure (25 tested cells not stated; "nine" only in words), so its criterion is unchanged. |
| 3 | Provider-unavailable UI state (browser) | **PASS** | Docker Compose with `LLM_PROVIDER=ollama` and an unreachable `OLLAMA_BASE_URL` (no key involved), in Chrome. With fallback off, the UI shows "Analyst unavailable: LLM unavailable and fallback disabled…" (HTTP 503) and the map and targets keep working (`reports/analyst_browser/4_provider_unavailable_503.jpg`). With fallback on, the answer is shown with a "Deterministic fallback used (requested ollama)…" notice and a grounded badge (`5_provider_unavailable_fallback.jpg`). No console errors. |
| 4a | Capture @5/10/20 % area | **PASS** | REPORT §3 table: Capture@5, Capture@10 [95 % CI], Capture@20 and AUC for baseline, A, B, GBDT, PU bagging and both GA maps; 25 positive cells tested. |
| 4b | Success-rate curves, models **and GA** | **PASS** | `reports/figures/success_rate_curves.png` (embedded in REPORT §3): baseline, A, B, GBDT, PU bagging, GA comprehensive, GA consistently-mapped, plus the random line. |
| 4c | GA map comparison with the caveat | **PASS** | REPORT §3 rows and footnote: GA built knowing the deposit locations, so it is an optimistic reference. Both assessments are compared; paired CI given. |
| 4d | Top-10 targets with reasons | **PASS** | REPORT §4 table: 10 targets ≥10 km from known deposits, with coordinates, score and drivers. |
| 4e | Low-scoring deposit failure analysis | **PASS** | REPORT §4 and `reports/failure_analysis.md`: 9 of 25 cells below p80, with reasons. |
| 5 | Leakage rules 1–4 | **PASS** | All 239 tests pass, including: **(1)** GA maps never features: `test_no_ga_potential_or_deposit_layer_is_a_feature`, `test_ga_potential_layer_cannot_be_promoted_to_feature`, `test_ga_columns_never_in_ml_features`, `test_ga_columns_not_in_model_inputs`. **(2)** no deposit-derived features: the layer-audit tests above. **(3)** spatial CV with blocks ≥50 km and separation: `test_block_size_is_at_least_50km`, `test_splits_disjoint_and_buffer_respected`, `test_real_folds_have_positives_and_respect_buffer`. **(4)** fitting inside folds: `test_imputer_and_scaler_fitted_on_training_rows_only`, nested inner-CV C. The baseline is label-free: `test_baseline_is_label_free_by_construction`. |
| 6 | Essential pipeline < 30 min | **PASS** (re-measured after optimisation) | Two valid uncached clean runs (fresh `git archive`, empty `data/`, downloads included): **20 min 59 s** and **24 min 56 s**. Raw download to usable app (plus `docker compose up`, 9.1 s): 21 min 08 s and 25 min 05 s. A third run (32 min 17 s) is excluded: the Windows event log shows 18 min of laptop standby during it. Details in §2 and `reports/final_optimization_and_cleanup.md`. The earlier pre-optimisation runs (31:08, 33:54) are kept below for the record. |
| 7 | README: track, ≤5 setup commands, architecture diagram, tests, trade-offs, limitations, future work | **PASS** | "Track: AI/ML" at the top. Quickstart has 4 commands. Mermaid architecture diagram. "Tests and evaluation", "Decisions and trade-offs", "Limitations" and "Another week" sections. The runtime statement now uses the measured values. |
| 8 | REPORT: mandatory sections, ≤4 pages | **PASS** | Inventory/layer audit (§1), label counts per step (§1), method and leakage (§2), validation table and curves including GA (§3), top-10 targets and failure analysis (§4). Rendered with `scripts/render_report_html.py` and headless Chrome: `/Count 4`. |
| 9 | AI_USAGE: AI assistance and actual hours | **FAIL** (developer action) | Tools, a per-phase log, human decisions, mistakes and verification are documented; Groq and this audit were added. The **Hours** column says "to be filled in by developer" in every row. The agent did not invent hours. |
| 10 | eval/: 10 questions, real Groq results, transcripts, groundedness | **PASS** | `eval/questions.yaml` (Q1–Q10 + R/U/C); `eval/groq_initial_results.json` and `eval/groq_final_results.json` (real Groq `openai/gpt-oss-20b`, 2026-12-07); `eval/groq_transcripts.jsonl`, `eval/transcripts/groq/*.md`, `eval/archive/groq_initial_transcripts/`; `eval/groundedness_results_groq.csv`. Final Q1–Q10: 10/10, with 511/511 numbers supported. |
| 11 | GA CC BY 4.0 attribution in README and footer | **PASS** | README "Attribution" section and `frontend/src/lib/format.ts` `ATTRIBUTION`, pinned by `lib.test.ts`. Visible in the footer in every browser screenshot, together with the Murr et al. (2019) and Huston et al. citations. |
| 12 | No secrets in tracked files or history | **PASS** | `git grep` for `gsk_…`, `sk-…`, `AKIA…`, private-key headers and quoted key/secret/token/password assignments: 0 hits. `git log --all -p` with the same patterns: 0. No `.env`, `.pem` or `.key` was ever committed. `.env` is ignored (`.gitignore:10`). |
| 13 | Regression tests after changes | **PASS** | After the optimisation cycle: `pytest` 240 passed; `ruff check` and `ruff format --check` clean; Vitest 43 passed; typecheck and ESLint clean; deterministic eval 10/10, 8/8, 10/10, 4/4 (output identical to the committed run apart from latency). The real Groq run after the `Analyst.ask` refactor passed Q1–Q10 10/10, with 163/163 numbers supported and 6/7 LLM answers accepted (`eval/groq_post_refactor/`). |
| – | Demo video ≤5 min | **NOT VERIFIED** | Only `docs/demo_script.md` is in the repository; no video file and no link found. |
| – | Two-step Docker run on a clean checkout | **PASS** (step 1 re-measured) | Step 1 was re-run twice today from clean copies (§2). Step 2 (`docker compose up`) was used for all browser checks today. |

## 2. Pipeline runtime (requirement 6)

**After optimisation (2026-12-07, parallel spatial-CV folds):** clean benchmark 2 took 1,259 s (20:59) and benchmark 4 took 1,496 s (24:56); `train_evaluate` took 436 s and 499 s. The per-step table, memory figures, the standby-invalidated benchmark 3 and the equivalence checks are in `reports/final_optimization_and_cleanup.md`. The table below is the **pre-optimisation** measurement that motivated the change.

| Step | Run 1 s | Run 2 s | Mandatory? |
|---|---:|---:|---|
| download (network) | 147 | 194 | yes |
| smoke, grid, labels, baseline | 10 | 10 | yes |
| inventory (`--no-stats`) | 18 | 22 | yes; exact raster stats were 1,122 s, are used by no later step, and are now optional |
| layer_audit | 225 | 264 | yes |
| features | 38 | 33 | yes |
| ga_reference | 61 | 80 | yes (GA comparison) |
| train_evaluate | 690 | 1,149 | yes, but contains exploratory contrasts (see below) |
| failure_analysis | 13 | 24 | yes |
| uncertainty refits | (in stretch) | 187 | needed by explanations (coverage/uncertainty overlay) |
| ablations | (in stretch, 579 total) | not run | **optional** STRETCH; now `--with-optional` |
| baseline_sensitivity | 12 | 12 | exploratory (cheap; kept) |
| explanations, layers | 77 | 58 | yes |
| **Wall time** | **1,868 (31:08)** | **2,034 (33:54)** | |

Inside `train_evaluate`, the CV seconds (run 2 vs the dev build) are:
- Model A: 120 / 306
- A with random CV: 309 / 164
- nested PU bagging: 356 / 112
- GBDT: 112 / 115

So timing noise alone spans more than 4 minutes. Part of `train_evaluate` is exploratory rather than mandatory: the nested PU bagging (exploratory per `docs/model_selection_protocol.md`), the 25 km contrasts and the GBDT (an optional MUST). Moving them out of the default run would make "under 30 min" robust. I did not do it, because it changes the published validation reports and the audit was limited to no new development.

## 3. Remaining blockers

1. ~~Runtime above 30 min.~~ **Resolved** by fitting the folds in parallel, without moving any validation out of the default run: 21.0 and 24.9 min measured.
2. **AI_USAGE hours.** The developer must enter the actual hours for each phase.
3. **Demo video.** Record it (≤5 min) per `docs/demo_script.md` and link it, or confirm it is submitted separately.

## 4. Changes made in this audit

- `src/analyst/service.py`, `src/analyst/router.py`: clarification for location-less cell questions; "limits/weakest" questions go to the score answer. Test in `tests/test_analyst_agent.py`.
- `eval/run_eval.py`, `tests/test_eval_checks.py`, `eval/rescore_stored.py`, `eval/groq_final_rescored.json`: R8 criterion fix and a disclosed re-score of the stored answers; originals untouched.
- `scripts/run_all.py`, `scripts/stretch_uncertainty_ablation.py`, `tests/test_run_all.py`: inventory without exact statistics; uncertainty refits split from the optional ablations (`--with-optional`).
- `README.md`, `docs/ml_upgrade.md`, `AI_USAGE.md`, `reports/ai_analyst_final_validation.md`: measured runtime; Groq tool row and phase row (hours left blank); C2.1/R8 notes.
- `reports/analyst_browser/4_*.jpg`, `5_*.jpg`: provider-unavailable screenshots.
- Note: the `geomine-pipeline` Docker image was missing partway through the audit and was not deleted by the agent. It was rebuilt with the documented `docker build --target pipeline -t geomine-pipeline .`.
- Optimisation cycle (same day): parallel spatial-CV folds, refactors, a fold-isolation test, ruff formatting, the codebase walkthrough and four clean benchmarks. See `reports/final_optimization_and_cleanup.md`.
