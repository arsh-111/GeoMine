# Final optimisation and cleanup (2026-12-07, branch `upgrade/mlpipeline`)

All measurements below were executed on 2026-12-07 in Docker. Nothing is estimated unless marked "derived".

**Result: the core pipeline runs in 21.0 min and 24.9 min in two valid clean runs, under the 30 min requirement.** Scientific outputs are unchanged: every validation metric, figure, prediction map, explanation, target and the model-selection outcome are byte-identical to the previous build. The only numeric difference is in out-of-fold log-odds, at most 2.6e-7, explained in §3.

## 1. Benchmark setup

- **Host:** Windows 11 laptop, Intel Core i5-11300H (4 cores / 8 threads), 15.7 GB RAM, no GPU.
- **Docker:** 8 CPUs and 7.63 GiB RAM available to containers.
- **What each run does:** `git archive HEAD` plus the working-tree code changes go into a fresh directory with an **empty `data/`**. Then `python scripts/run_all.py` runs in the `geomine-pipeline` image: all mandatory steps, **raw downloads included**, and no `--with-optional`.
- **Memory:** sampled with `docker stats` roughly every 10 s, so short spikes can be missed. `train_evaluate` also records its own peak RSS.
- **No other heavy work during the timed runs.**

## 2. Runtime

| Step | Before (clean run 2) s | **Benchmark 2** s | Benchmark 3 s (invalid, see below) | **Benchmark 4** s |
|---|---:|---:|---:|---:|
| download (network) | 194 | 193 | 160 | 190 |
| smoke, grid, labels, baseline | 10 | 12 | 11 | 11 |
| inventory (`--no-stats`) | 22 | 22 | 19 | 59 |
| layer_audit | 264 | 243 | 205 | 337 |
| features | 33 | 45 | 31 | 48 |
| ga_reference | 80 | 111 | 46 | 98 |
| **train_evaluate** | **1,149** | **436** | 1,329 | **499** |
| failure_analysis | 24 | 13 | 11 | 17 |
| uncertainty | 187 | 129 | 88 | 177 |
| baseline_sensitivity | 12 | 9 | 7 | 14 |
| explanations, layers | 58 | 45 | 30 | 46 |
| **Pipeline wall time** | **2,034 (33:54)** | **1,259 (20:59)** | 1,937 (32:17) | **1,496 (24:56)** |
| `docker compose up` until API healthy and UI + `/api` proxy serving | – | 9.1 | – | 9.1 |
| **Raw download → usable application** | – | **1,268 (21:08)** | – | **1,505 (25:05)** |
| Peak container memory (sampled) | – | not recorded | 2.11 GiB | 1.88 GiB |
| Peak RSS of `train_evaluate` (self-reported) | – | 884 MB | 928 MB | 901 MB |

How to read the table:
- **Application startup** was measured once, after the benchmarks, from `docker compose down` to a healthy API and a UI serving through its `/api` proxy. The API and UI images already existed; image builds are a one-time setup step and are not included.
- **The end-to-end row** adds that 9.1 s to each pipeline time.
- **Peak memory:**
  - The sampled peaks are below the 7.63 GiB Docker limit.
  - Benchmark 1 sampled 5.57 GiB, but only while running the rejected threaded `layer_audit` (§4), which read seven full-resolution rasters at once.
  - Benchmark 2's sampler was stopped by the host when free RAM ran critically low; the container itself finished normally.

**Benchmark 3 is not a valid timing.** The Windows event log shows the laptop in Modern Standby from 13:32:03 to 13:50:00 UTC (Kernel-Power events 506/507, 1,077 s). That window coincides exactly with the random-CV contrasts: `B_random` normally takes 1–2 s and took 322 s. Benchmark 4 was then run with a keep-awake request from the calling process (`SetThreadExecutionState`, no power setting changed), and its window has no Kernel-Power events. Benchmark 3's artefacts are still valid, because sleep does not change the computation; they are used in §3.

Step times vary by up to 2–3× between runs on this laptop, as `layer_audit`, `inventory` and `ga_reference` show above, because of host load and memory pressure. The margin under 30 min is 5–9 min.

### Where the time went

`train_evaluate` ran 11 cross-validation configurations one fold at a time:
- the main CV for A, B, GBDT and PU bagging;
- the 25 km buffer and random-CV contrasts;
- nested PU bagging.

Inside one fold the work is mostly single-threaded: lbfgs logistic regression on ~130,000 rows, and an inner spatial CV over the C grid. The 5 outer folds are independent, so `cross_validated_scores` now fits them in 5 worker processes (`joblib`, loky backend). Model A's CV fell from 120–306 s to 39–90 s.

## 3. Scientific equivalence

The comparison is byte-level over every file under `data/processed`, `data/outputs` and `reports`: 99 files per run.

| Compared | Byte-identical | Different |
|---|---:|---|
| Benchmark 2 vs previous dev build | 88 | 11 (below) |
| Benchmark 3 vs previous dev build | 88 | same 11 |
| Benchmark 3 vs benchmark 2 | 92 | 7: timing and timestamp fields only |
| Benchmark 4 vs benchmark 2 | 92 | 7: timing and timestamp fields only |

The 11 files that differ from the dev build:
- **Timing, memory and timestamp fields only:** `manifest.json` and `model_card.json` (`created_utc`, `train_s`, `peak_rss_mb`), `validation_meta.json` (`train_s`, `peak_rss_mb`), `validation.md` (the `train_s` column and the peak-RSS sentence), `baseline_sensitivity.csv/.md` (`runtime_s`), and `download_manifest.json` (`downloaded_at_utc`; SHA-256 and sizes unchanged).
- **Inventory reports** (`gdb_inventory.*`): the dev copies were produced before inventory switched to `--no-stats` (the earlier audit commit), so their raster-statistics column differs. All later runs agree with each other.
- **`oof_scores.parquet`:** float-level differences, below.

Byte-identical across all runs, and therefore unchanged:

| Item | File(s) |
|---|---|
| Geological features | `data/processed/features.parquet`, layer audit |
| Labels | `labels_strict.parquet`, `labels_sensitivity.parquet`, `label_deposits.parquet`, label-count reports |
| Spatial fold assignment | `reports/validation_folds.csv`, `reports/figures/folds.png` |
| Validation metrics: AUC, capture@5/10/20, bootstrap CIs, paired tests | `validation_metrics.csv`, `validation_paired.csv`; `validation.md` apart from `train_s` |
| Success-rate curves (incl. GA) | `reports/figures/success_rate_curves.png` |
| Model predictions (served maps) | `ml_scores.parquet`, `baseline_scores.parquet`, joblib models |
| Explanations, coverage, uncertainty | `cell_table.parquet` (the table the API serves), `uncertainty.parquet` |
| Top-10 targets | computed by the API from `cell_table.parquet`, which is identical; REPORT §4 unchanged |
| Model selection | `served_model: baseline` (incumbent retained); the selection block in `validation_meta.json` and `validation.md` differs only in timing fields |
| Map overlays | all files in `data/outputs/layers/` (PNGs and bounds) |

**Out-of-fold scores (`oof_scores.parquet`, 191,718 rows), benchmark 2 vs dev build:**

| Column | max \|Δ\| | Share of cells with equal rank |
|---|---:|---:|
| `oof_A` | 2.6e-7 | 0.9947 |
| `oof25_A` | 1.0e-8 | 0.9912 |
| `oof_B`, `oofrandom_B` | ≤1.4e-10 | 1.0000 |
| `oofrandom_A` | 3.5e-13 | 0.9971 |
| PU bagging columns | ≤1.8e-15 | 0.996–0.998 |

Benchmarks 2, 3 and 4 produce byte-identical `oof_scores.parquet`, so the parallel version is deterministic from run to run. The rank changes affect only near-tied cells: with differences this small, cells whose scores coincide to ~1e-7 swap order. No positive cell's rank changes enough to alter any reported metric, as the identical metric files confirm.

**Why the scores move by up to 2.6e-7.**
- Logistic regression (lbfgs) evaluates its loss and gradient through BLAS matrix products, whose sums are split across threads.
- In the sequential run one process used all 8 BLAS threads. In the parallel run loky limits each worker to `cpu_count // n_jobs` threads to avoid oversubscription.
- A different thread count splits the sums differently, and floating-point addition is not associative. The last bits of each gradient therefore change, and the optimiser stops at a point that differs at the level of its convergence tolerance.
- Model A's fits are the least tightly converged, which explains its 2.6e-7 on log-odds of order 1–10.
- Forcing all 8 threads per worker to reproduce the old bits made the run slower than the sequential version, because 5 × 8 threads compete for 8 CPUs. That experiment was stopped and discarded.

### Fold isolation and leakage rules

The parallel code only changes *where* each fold is fitted. Each worker receives that fold's `FoldSplit` and calls the same `fit_model(kind, X, sp.train, ctx, cfg)` as before.

| Rule | Status after the change | Evidence |
|---|---|---|
| 1. GA potential maps never features | unchanged | `test_no_ga_potential_or_deposit_layer_is_a_feature`, `test_ga_potential_layer_cannot_be_promoted_to_feature`, `test_ga_columns_never_in_ml_features`, `test_ga_columns_not_in_model_inputs` |
| 2. No deposit-derived features | unchanged | layer-audit tests; `features.parquet` byte-identical |
| 3. Spatial block CV ≥50 km with buffer | unchanged | `test_block_size_is_at_least_50km`, `test_splits_disjoint_and_buffer_respected`, `test_real_folds_have_positives_and_respect_buffer`; `validation_folds.csv` identical |
| 4. Everything fitted inside the training fold | unchanged | Imputer, scaler, C selection (inner spatial CV) and PU bagging all live inside `fit_model`, which only sees `sp.train`. Existing tests: `test_imputer_and_scaler_fitted_on_training_rows_only`, `test_inner_cv_never_sees_outer_test_rows`. **New:** `test_parallel_cv_matches_per_fold_fits_and_ignores_test_labels` checks two things. (a) The parallel out-of-fold scores equal a standalone fit of each fold. (b) Permuting a fold's own test labels leaves that fold's out-of-fold scores unchanged. |

## 4. Code changes

| Change | Type | Effect |
|---|---|---|
| `src/models/pu_logistic.py`: outer folds fitted in parallel (`_fit_and_score`, `joblib.Parallel`) | performance | `train_evaluate` 690–1,149 s → 436–499 s. Methodology unchanged; tolerance in §3 |
| `scripts/layer_audit.py`: seven raster checks in threads | **rejected and reverted** | GDAL's OpenFileGDB raster reader raised `RuntimeError … filegdbtable.cpp line 1809` under concurrent reads, which failed benchmark 1. The file is back at its committed version |
| `src/analyst/service.py`: `Analyst.ask` split into `_needs_location`, `_ask_llm` (returns `_LlmOutcome`) and `_attempt` | readability | Same order: guard → clarify → LLM loop with one grounded rewrite → deterministic fallback → withhold. Same response fields. The module docstring now says an ungrounded final answer is withheld; it previously said it was returned labelled |
| `scripts/train_evaluate.py`: `fit_final_models`, `plot_success_curves`, `plot_folds` extracted from `main()` | readability | `main()` reads as the protocol; figures byte-identical |
| `src/utils/config.py`: unused `repo_path()` removed | cleanup | no references anywhere |
| `scripts/download_data.py`, `scripts/inventory.py`, `src/ingestion/download.py`, `src/ingestion/inventory.py`: `ruff format` | formatting | layout only (ruff's formatter does not change behaviour); `ruff format --check` now passes repo-wide |
| `tests/test_pu_training.py`: parallel fold-isolation test | test | see §3 |
| `docs/codebase_walkthrough.md` | docs | new; claims checked against code and configs |

### Cleanup inventory

| Item | Decision | Reason |
|---|---|---|
| Every Python module under `src/`, `scripts/`, `eval/` | KEEP | Each is reachable from `run_all.py`, the API, the MCP server, the eval or the tests. The unreferenced-function scan found only `repo_path`, now removed; the other hits are dispatched dynamically (deterministic `_<intent>` renderers, FastAPI route handlers) |
| Every frontend file, CSS class and npm dependency | KEEP | Each file has an importer; each class and dependency is used |
| Ablations | OPTIONAL (already) | `--with-optional`; not needed by the served app or the headline claims |
| `geopandas` in `pixi.toml` | KEEP (not changed) | No `import geopandas` in tracked code, but it is part of the documented conda-forge geospatial stack and is not checked in user-owned notebooks (`Colab/`). Removing it was not verified safe across all paths, so it was left alone |
| `pyproject.toml`, `Assets/`, `Colab/`, `result/`, `uv.lock` | untouched | user-owned uncommitted changes |

## 5. Tests and evaluation (executed after all changes)

| Check | Result |
|---|---|
| `pytest` (Docker) | **240 passed** (239 previously + 1 new) |
| `ruff check src scripts tests eval` | clean |
| `ruff format --check src scripts tests eval` | 190 files formatted |
| Vitest | 43 passed (7 files) |
| `npm run typecheck`, ESLint | clean |
| Deterministic eval (`eval/run_eval.py --provider deterministic`) | primary 10/10, secondary 8/8, unseen 10/10, conversations 4/4. Output identical to the committed run apart from latency, so the committed files were kept |
| Groq eval, 10 official questions (refactored `Analyst.ask`, real `openai/gpt-oss-20b`) | **10/10 passed**, 163/163 numbers supported; LLM answer accepted on 6/7 tool-routed questions, and Q4 failed grounding so the deterministic answer was shown. An earlier run with 5 s pauses also passed 10/10, but 6 questions fell back after HTTP 429 per-minute budget limits, which exercised the fallback path. Both runs are saved in `eval/groq_post_refactor/`; the earlier Groq results are unchanged |
| `docker compose up` + checks through the UI proxy | `/health` ready with all four model versions; `/models` `served_model: baseline`; `/explain` near Cloncurry (score 44.4, p91.3, 3 drivers, high confidence); `/targets?n=10&min_km_from_known=10` returns 10; 11 PNG layers; deposits GeoJSON (113 features); `/ask` grounded with `explain_cell`; a location-less "Which component limits the score most?" gets "Which location do you mean?" with no tool call |
| Browser (Chrome, `localhost:8081`) | Map, legend, deposits, target list and footer render. Clicking target 1 zooms to it and fills the panel: score, percentile, components, drivers, coverage, GA reference. No console errors |

Known limitation (router, not changed in this cycle): "What is the score of this cell?" with no location gets the help text rather than the location question, because that phrasing does not match a cell intent. Neither answer invents a location.
