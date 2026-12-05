# TASKS — GeoMine IOCG Prospectivity Prototype (AI/ML track)

Status legend: `[ ]` not started · `[~]` in progress / partially done · `[x]` done **and verified (executed)** · `[!]` blocked/failed (see note)

## Phase 1 — Environment & Data Audit
- [x] Repo scaffold: `.gitignore`, `.env.example`, `TASKS.md`, `configs/*.yaml`, `pixi.toml`, `pyproject.toml`, `Dockerfile` (pipeline stage)
- [x] Environment: Docker-only (decision 2026-12-04; Smart App Control stays enabled). `pipeline` image built from `pixi.lock`.
- [x] GDAL ≥ 3.7 smoke test + open a raster inside the geodatabase (`scripts/smoke_test_gdal.py`): GDAL 3.12.3, passed in Docker
- [x] Scripted download of Dataset 1, Dataset 2, and reference files with HTTP/size/SHA-256/readability checks (`scripts/download_data.py`): all 6 OK
- [x] Pin verified SHA-256 + byte sizes into `configs/data_sources.yaml`
- [x] Full package layer inventory (2 gdbs + nested ZIPs) → `reports/gdb_inventory.{csv,json,md}`: 87 layers, 0 failed, 1 unreadable (CDF polygon; shapefile copy readable)
- [x] Appendix A column/class inspection → `reports/appendix_a_inspection.{json,md}`
- [x] Layer audit (`scripts/layer_audit.py`): 86 layers → 31 feature / 10 baseline_only / 45 excluded; S/D/P/T decoded; thin + missing rules per layer; rule-6 scan clean; S4 ≡ T1a (pixel-identical) recorded
- [x] Decision: grid extent = GA raster footprint; sea cells kept + documented (no data-derived coastline, `reports/sea_boundary_probe.md`)
- [x] 2 km `EPSG:3577` grid + valid-cell mask + metadata (`scripts/build_grid.py`): 434×479, 191,718 valid cells; lat/lon ↔ cell round-trip tested
- [x] Strict IOCG classes committed in `configs/deposit_classes.yaml` (DG 801) + sensitivity set (4 named deposits) + IOA exclusion
- [x] Labels with counts after every filter step (`scripts/build_labels.py`): 28 strict deposits → 25 positive cells; sensitivity +4 cells
- [x] Tests: download verification helpers + locked places config (7 passing)
- [x] Tests: grid/CRS, labels, layer audit/leakage (36 passing in total)

## Phase 2 — Features & Baseline (MUST)
- [x] `configs/features.yaml` populated for all 4 components (31 features: source 7, energy 8, pathway 5, deposition 11)
- [x] Per-cell feature table (`scripts/build_features.py`): 191,718 cells × 31 features + footprint_frac; GDAL average resampling (tested on synthetic rasters); D3/P3 zero = missing (696/704 cells)
- [x] S4/T1a: both in baseline, T1a dropped from ML feature list (decision 2026-12-04)
- [x] Label-free baseline (`scripts/build_baseline.py`): max → fuzzy OR → clip [0.01,1] → equal-weight geometric mean; exact log decomposition (error 0); behaviour notes in `reports/phase2_summary.md`
- [x] Leakage guard tests (feature-table denylist; baseline API has no label input; extra label/GA columns cannot change scores)
- [x] Initial `scripts/run_all.py` (download → smoke → inventory → layer_audit → grid → labels → features → baseline; `--only/--skip`)

## Phase 3 — ML Model & Spatial Validation (MUST)
- [x] Regularised logistic regression, PU background = all unlabelled training cells >10 km from training positives (Model A: 30 layers; Model B: 4 log-components)
- [x] Spatial block CV: 50 km blocks, 5 folds × 5 positive cells, 10 km buffer (25 km sensitivity), nested inner spatial CV for C
- [x] Metrics: AUC, capture @5/10/20 %, success-rate curves, n tested: baseline, A, B, GBDT, **both GA maps** (`reports/validation.md`)
- [x] Pooled OOF (within-fold percentiles) + per-fold spread + block-bootstrap CIs + paired differences; random-CV contrast; leave-one-district-out
- [x] Failure analysis (`reports/failure_analysis.md`): 9/25 positive cells < p80
- [x] GBDT (depth 2, monotone): not kept (paired capture@10 −0.04 [−0.16, 0.00]), reported as a negative result
- [x] Stretch 1: per-cell uncertainty (55 refits) + component and ε ablations (`reports/ablation_uncertainty.md`)
- [x] Decision (2026-12-04): the API serves the label-free baseline; Models A/B shown alongside as comparisons

## Phase 4 — Explanations & API (MUST)
- [x] Exact decompositions: baseline (deductions sum to 100 − S; layer points sum to S − floor; max error 4e-14) and Model A/B linear attributions (sum + intercept = log-odds; 1.4e-14), tested
- [x] Layer-level top-3 drivers tagged with component; coverage flags (missing / thin / edge / far / unstable / disagree / offshore) → confidence high/medium/low (rule revised once from label-free distributions; see configs/explanations.yaml)
- [x] FastAPI `/health /meta /cell /explain /targets /layers` (+ `/layers/{name}.png`, `/layers/{name}/meta`, `deposits.geojson`, `targets.geojson`), typed schemas, 422/404/503
- [x] Offshore: approximate hand-drawn Gulf polygon (places.yaml), confidence low, excluded from targets by default
- [x] `min_km_from_known` uses all 113 in-grid Appendix A deposits (`known_deposits.parquet`), post-hoc only
- [x] Docker `api` stage + `docker-compose.yml`; strict startup fails fast (exit 3) without artefacts; container healthy
- [x] `POST /ask` (Phase 6)

## Phase 5 — Map UI & Layer Overlays (MUST)
- [x] PNG + bounds overlays (score, 4 components, Model A/B, confidence, uncertainty) served by the API; GeoJSON deposits/targets
- [x] React 19 + TS 5.9 + Vite 8 + MapLibre 6: score map (`raster-resampling: nearest`), deposits (strict IOCG rings / other dots), click-to-explain, numbered targets list (fly-to + explain), component radio + overlay toggles/opacity, legend from `/layers` meta ("Relative ranking, not probability."), confidence badge + missing/thin layers, loading skeletons, 404/422/503/unreachable messages, footer attribution
- [x] OSM raster basemap with attribution; offline fallback banner verified (tiles blocked → overlays, deposits, explanations still work)
- [x] Typed client generated from `frontend/openapi.json` (snapshot drift test `tests/test_openapi_snapshot.py`); ESLint bans raw `fetch` outside `src/api/client.ts`
- [x] Driver notes rewritten from GA's criteria workbook wording (`test_feature_notes_are_specific`)
- [x] Verify PNG crispness at 2 km: headless Chrome at zoom 6/9/11 — crisp 2 km blocks, no XYZ tiles needed (`reports/figures/phase5/`)
- [x] Vitest (26 tests) + tsc + ESLint + build, also enforced in the `frontend` Docker build stage; nginx proxies `/api`, compose `frontend` service (`UI_PORT`, default 8080)
- [x] AskPanel wired to `POST /ask` (Phase 6)

## Phase 6 — Grounded Analyst & Eval (MUST)
- [x] `LLMProvider` base + `deterministic` (default) + `ollama`; env-driven selection; timeout/retry/fallback (`src/analyst/`)
- [x] Tools bound to in-process API services (no network/DB); policy guard (override, probability, prices, unavailable data) always deterministic
- [x] Numeric grounding validator + probability-wording check; LLM answers with no successful tool call count as ungrounded (added after eval run 1)
- [x] `POST /ask` (typed `AskRequest`/`AskResponse`, 422/503), `failure_cases.json` artefact, OpenAPI + TS types regenerated
- [x] AskPanel: 10 question chips, free text, grounded/provider/fallback badges, tool trace, citations fly the map + explain
- [x] Verify local Ollama tool-calling on 16 GB: qwen2.5:1.5b works only in prompt mode (native mode: Ollama 0.40.19 drops the calls); LLM answer accepted on 4/15 tool-routed eval questions
- [x] `eval/` harness, both providers: deterministic 10/10 + 8/8; ollama final answers 10/10 + 8/8 (11/15 via deterministic fallback); Q8 cell from real data (c_319_304)
- [x] Compose: `OLLAMA_BASE_URL` default `host.docker.internal`, optional `--profile ollama` service

## Phase 7 — Packaging, Verification & Handover (MUST)
- [x] Branch `phase7-packaging-docs`; decision: keep `qwen2.5:1.5b` (no 7B pull, memory)
- [x] Two-step run verified on a clean `git clone` (`run_all.py` → `docker compose -p geomine-clean up --build`, `UI_PORT=8081`): all 14 steps ok in 44.6 min; every data artefact byte-identical to the dev build (manifest differs only in `created_utc`); UI/health/explain/ask OK; empty `data/` → exit 3; 174 tests + deterministic eval 10/10 + 8/8 in the clone (`reports/phase7_reproducibility.md`)
- [x] `REPORT.md` — 4 A4 pages by headless-Chrome PDF print (`scripts/render_report_html.py`)
- [x] `README.md` (track, quickstart, architecture, API, env vars, port overrides, decisions, limitations, attribution), `AI_USAGE.md` (hours column left to developer), `Makefile`
- [x] UI polish ("survey sheet"): map-first layout, tabs, on-map legend, percentile ruler, safe answer rendering; 41 Vitest + browser checks at 1280×800 / 1440×900; `/code-review` findings fixed (`reports/phase7_summary.md`)
- [x] Demo script `docs/demo_script.md` (4:45, flows verified in Phases 5–6)
- [ ] Record the demo video (developer)
- [ ] Fill in hours in `AI_USAGE.md` (developer)
- [x] Opt-in Groq provider (`LLM_PROVIDER=groq`, approved 2026-12-05, CLAUDE.md §1 amendment): native tool calling, 429/pacing, grounding + deterministic fallback, mocked tests (`tests/test_groq_provider.py`)
- [x] Groq eval (18 questions, `openai/gpt-oss-20b`): paced run 14/15 own answers grounded, final 8/10 + 7/8 (Q5, Q8, R5 miss criteria); default-cap run archived (10/15 rate-limit fallbacks). Gemini not planned

## AI/ML STRETCH (only after all MUSTs pass, in priority order)
1. [x] Per-cell uncertainty (fold / bootstrap spread) + component ablations (Phase 3, `reports/ablation_uncertainty.md`)
2. [ ] Calibration diagnostics + "what would change this score" counterfactual
3. [ ] Caching / skip-unchanged steps + loud data-validation checks
4. [ ] GA swipe comparison, XYZ tiles (if needed), keyboard/mobile polish, CI, p95 < 200 ms `/cell`, hosted demo
