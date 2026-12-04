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
- [ ] Per-cell feature table (Parquet), correct resampling per layer type, NoData preserved (D3/P3 zero = missing)
- [ ] **DECISION NEEDED:** S4/T1a duplicate handling (proposal in `configs/features.yaml`)
- [ ] Label-free baseline: component scores in [ε,1], weighted geometric mean → 0–100; a-priori weights
- [ ] Leakage guard tests (no deposit-derived or GA-potential columns)

## Phase 3 — ML Model & Spatial Validation (MUST)
- [ ] Regularised logistic regression (PU: positives vs. background sample outside buffer)
- [ ] Spatial block CV (≥ 50 km blocks, buffer), nested inner CV for hyperparameters
- [ ] Metrics: AUC, capture @5/10/20 % area, success-rate curves, deposits tested — baseline, ML, **both GA maps**
- [ ] Pooled OOF + per-fold spread + bootstrap CIs; random-CV contrast (labelled)
- [ ] Failure analysis of low-scoring known deposits
- [ ] (optional) gradient boosting

## Phase 4 — Explanations & API (MUST)
- [ ] Exact log-decomposition (baseline) / linear attributions (ML), tested to sum
- [ ] Layer-level top-3 drivers with component tag; coverage flag (missing / thin / confidence)
- [ ] FastAPI `/health /meta /cell /explain /targets /layers/... POST /ask`, typed schemas, validation, 422/404/503
- [ ] API Dockerfile stage; startup artefact check (fail fast); API tests

## Phase 5 — Map UI & Layer Overlays (MUST)
- [ ] PNG + bounds overlays (score, 4 components, coverage/uncertainty); GeoJSON deposits/targets
- [ ] React + TS + MapLibre: score map, deposits, click-to-explain, targets list (pan/zoom), component toggles, legend, coverage, loading/error states, footer attribution
- [ ] Verify PNG crispness at 2 km
- [ ] Vitest + tsc + ESLint

## Phase 6 — Grounded Analyst & Eval (MUST)
- [ ] `LLMProvider` base + `deterministic` + `ollama`; env-driven selection; timeout/retry/fallback
- [ ] Numeric grounding validator; unavailable-data + probability-refusal handling
- [ ] Verify local Ollama model tool-calling on 16 GB RAM
- [ ] `eval/` harness for the 10 acceptance questions (both providers), Q8 cell from real thin-flag data

## Phase 7 — Packaging, Verification & Handover (MUST)
- [ ] Two-step run verified on a clean checkout (`run_all.py` → `docker compose up`)
- [ ] `REPORT.md` (≤ 4 pages), `README.md`, `AI_USAGE.md`, demo video ≤ 5 min

## AI/ML STRETCH (only after all MUSTs pass, in priority order)
1. [ ] Per-cell uncertainty (fold / bootstrap spread) + component ablations
2. [ ] Calibration diagnostics + "what would change this score" counterfactual
3. [ ] Caching / skip-unchanged steps + loud data-validation checks
4. [ ] GA swipe comparison, XYZ tiles (if needed), keyboard/mobile polish, CI, p95 < 200 ms `/cell`, hosted demo
