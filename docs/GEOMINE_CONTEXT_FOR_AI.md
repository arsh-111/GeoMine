# GeoMine — Compact Context for AI Assistants

Paste this into an AI session to give it accurate project context. Full detail is in
`docs/GEOMINE_SOURCE_OF_TRUTH.md`.

## Snapshot
- Branch `upgrade/mlpipeline`, commit `3eb9f2f9035ca7584f42a15735640ca9c8c11704`, 2026-12-07.
- Status: technically ready. Remaining work belongs to the developer: AI_USAGE.md hours and the demo video.
- Track: AI/ML.

## Hard rules (CLAUDE.md §3)
1. GA potential maps are for comparison only: never features or labels.
2. No features derived from deposit locations.
3. Spatial block CV, blocks ≥ 50 km, with a buffer.
4. Everything fitted on labels stays inside the training fold.
5. The baseline is label-free.
6. Every layer is audited.
7. Unlabelled cells are never negatives.
8. Scores are relative rankings, never probabilities.
9. Classes are never broadened to improve metrics.
10. Nothing is fabricated.
11. Nothing is silently skipped.
12. No secrets committed.

## Stack
- Python 3.11, managed by pixi (conda-forge, GDAL ≥ 3.7): numpy, pandas, scikit-learn, scipy, joblib, pyproj,
  shapely, FastAPI/Pydantic, mcp (FastMCP).
- React 19, TypeScript, Vite, MapLibre GL 6, openapi-fetch, Vitest.
- nginx; Docker Compose.
- Windows host: Python runs only in Docker (Application Control blocks local Python).

## Data
- GA IOCG gdb (`130587_00_1.zip`): 31 feature rasters plus 10 GA potential maps used for comparison.
- Appendix A xlsx (`149917_01_1.xlsx`, 1,094 rows).
- Licence: CC BY 4.0.

## Grid
- EPSG:3577, 2 km cells, `x_min` 80000, `y_max` −1502000, 434 × 479.
- 191,718 valid cells: the cell centre lies in the GA raster footprint (lon 132.79–141.51, lat −21.69 to −14.19).
- Cell id `c_{row}_{col}`; row 0 is north.

## Labels
- Strict rule: principal group "Iron oxide copper-gold".
- Counts: 43 → 29 inside the bbox → 28 inside the footprint → **25 unique cells**.
- Sensitivity set: +4 deposits.
- 113 known deposits (any class) are used only for target filtering and display.

## Features
- Each feature is the GDAL `average` warp of the layer ÷ 1000.
- D3 and P3 treat zero as missing: 696 and 704 NaN cells.
- T1a is identical to S4: the baseline keeps both, the ML models drop T1a (30 features).

## Baseline (served)
- Criterion = max of its sub-layers.
- Component = clip(fuzzy OR, 0.01, 1).
- S = 100·∏ c_i^{¼}; percentile = rank(max).
- Exact decompositions: deductions sum to 100 − S; layer points + 1.0 = S.

## Models
| Model | Status | Description |
|---|---|---|
| A | comparison | imputer + scaler + L2 logistic regression (balanced), inner-CV C; final C = 0.003 |
| B | comparison | logistic regression on log components |
| GBDT | rejected | |
| PU bagging | experimental | 20 members, ratio 20, C = 1; mean log-odds; IG from the median cell |

## Cross-validation
- Seed 20261204.
- 50 km blocks, 5 folds with 5 positives each.
- 10 km buffer; PU background > 10 km from training positives.
- Folds run in parallel with joblib.
- Contrasts: 25 km buffer, random CV, leave-one-district-out.

## Results (pooled out-of-fold)
| Method | AUC | Capture@10 | Mean-fold AUC |
|---|---|---|---|
| baseline | 0.904 | 0.72 | 0.903 |
| A | 0.826 | 0.80 | – |
| B | 0.933 | 0.76 | – |
| PU bagging | 0.870 | 0.80 | – |
| GA comprehensive | 0.881 | 0.60 | – |
| GA coverage | 0.788 | 0.36 | – |

Leave-one-district-out AUC: A 0.367 / 0.243; baseline 0.965 / 0.803.

## Selection
- Protocol: `configs/cv.yaml: selection`, implemented in `src/models/selection.py`.
- Criteria: Δ ≥ 0.02 with CI lower bound > 0, capture and worst-fold guards, resource limits, layer-level
  attribution.
- Outcome: **the baseline stays served**. Model B fails only the layer-attribution check.

## Artefacts
- The API requires:
  - `data/outputs/cell_table.parquet` (160 columns);
  - `manifest.json`;
  - `layers/layers.json`;
  - `layers/deposits.geojson`;
  - `failure_cases.json`.
- Model versions:
  - `baseline-363212d8`
  - `modelA-C0.003-07bff567`
  - `modelB-babcd3c3`
  - `modelPUBAG-C1-n20-cb5269cb`

## API (FastAPI)
- Endpoints: `/health /meta /cell /explain /targets /models /layers... POST /ask`.
- Errors: 422 outside the study area or bad parameters; 404 off the grid; 503 when artefacts are missing.
- Business logic lives in `src/api/services.py`.

## Analyst
- `Analyst.ask` flow: guard → clarify → LLM (groq or ollama) with ≤ 4 tool rounds → grounding → 1 rewrite →
  deterministic fallback → withhold if still ungrounded.
- Default provider: deterministic. Groq (`openai/gpt-oss-20b`) is opt-in through the untracked `.env`.
- 10 tools wrap `services`.
- Eval: deterministic 32/32. Groq 10/10 system-level: LLM accepted on 6 of 7 tool-routed questions; Q6, Q7 and
  Q10 answered by the guard.

## MCP
- `src/mcp_server.py`: 10 tools over the same Toolbox, services and Analyst.
- Transport: stdio, or HTTP on :8001/mcp (compose profile `mcp`).
- **The analyst does not use MCP.**

## Deployment
1. `docker run --rm -v "${PWD}:/app" geomine-pipeline python scripts/run_all.py`: 21–25 min clean, including
   downloads.
2. `docker compose up`: healthy in 9.1 s. UI on :8080, API on :8000.

## Tests
- 240 pytest tests passed.
- 43 Vitest tests passed; tsc, ESLint and ruff clean.

## Known limitations
- 25 positives in two districts; wide CIs.
- 85 % of cells are > 100 km from any IOCG cell.
- No calibration.
- Coarse geophysics dominates many cells (thin).
- Grounding is pattern-based.
- Groq rate limits.
- The offshore polygon is approximate.

## Key paths
`configs/*.yaml`, `src/models/{baseline,spatial_cv,pu_logistic,evaluate,selection}.py`, `scripts/run_all.py`,
`scripts/train_evaluate.py`, `scripts/build_explanations.py`, `src/api/{main,services,store}.py`,
`src/analyst/{service,tools,grounding,router}.py`, `frontend/src/App.tsx`.

## Do not
- change the served model without approval;
- use GA potential or deposits as features;
- call scores probabilities;
- print `.env` values;
- run local Python outside Docker.
