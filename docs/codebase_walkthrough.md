# GeoMine codebase walkthrough

A practical guide to how GeoMine works and where to change it. For results see `REPORT.md`; for setup see `README.md`.

## 1. What GeoMine does

GeoMine ranks every 2 km cell of the Tennant Creek – Mount Isa region (191,718 cells) for iron-oxide copper-gold (IOCG) potential.

- **Inputs.** It uses only Geoscience Australia's mineral-potential input layers and GA's list of major deposits.
- **Served score.** A transparent, label-free *mineral-system baseline* produces the served score. Learned positive–unlabelled (PU) models are validated against it, and against GA's own maps, under spatial cross-validation.
- **The app.** A map shows the score; a panel explains any cell; a list gives exploration targets.
- **The analyst.** It answers questions using the same API, and every number it says is checked against tool output.

The score is a relative ranking, not a probability.

## 2. Architecture

```
GA downloads (data/raw) ──► scripts/run_all.py (step 1, Docker "pipeline" image)
   inventory → layer audit → 2 km grid → labels → features → baseline → GA reference
   → spatial-CV training/validation → failure analysis → uncertainty → explanations → map overlays
                          │ writes
                          ▼
         data/processed, data/outputs (Parquet, joblib, PNG)   +   reports/*.md
                          │ read once at startup (src/api/store.py)
                          ▼
   src/api/services.py  ◄── shared business logic (cell, explain, targets, meta, models)
     ▲            ▲                 ▲
     │            │                 │
 src/api/main.py  src/analyst/tools.py   src/mcp_server.py
 (REST, FastAPI)  (analyst tools)        (MCP tools)
     ▲            ▲
     │            └── src/analyst/service.py (guard → LLM tool loop → grounding → fallback)
     │
 frontend/ (React + MapLibre, nginx proxies /api)
```

One rule holds the design together: **everything a user sees comes from `src/api/services.py`**. The REST API, the analyst's tools and the MCP server all call the same functions, so they cannot disagree. `tests/test_analyst_agent.py::test_analyst_tools_return_the_same_facts_as_the_rest_api` checks this.

## 3. Execution flows

**Core pipeline** (`python scripts/run_all.py`): each step is a separate script run as a subprocess, and the pipeline stops at the first failure.

| Step | Script | What it produces |
|---|---|---|
| download, smoke | `download_data.py`, `smoke_test_gdal.py` | raw GA files with SHA-256 checks; GDAL ≥ 3.7 check |
| inventory, layer_audit | `inventory.py`, `layer_audit.py` | every layer listed and classified feature / baseline-only / excluded |
| grid, labels | `build_grid.py`, `build_labels.py` | 2 km EPSG:3577 grid; strict IOCG positive cells with counts per filter step |
| features, baseline | `build_features.py`, `build_baseline.py` | 31 layer features (0–1; the ML models use 30, dropping T1a = S4); label-free baseline score and components |
| ga_reference | `build_ga_reference.py` | GA's maps on our grid, for comparison only |
| train_evaluate | `train_evaluate.py` | spatial-CV metrics for every method, final models, model card, figures |
| failure_analysis, uncertainty | `failure_analysis.py`, `stretch_uncertainty_ablation.py --uncertainty-only` | low-scoring known deposits; per-cell refit spread |
| explanations, layers | `build_explanations.py`, `render_layers.py` | the per-cell table the API serves; PNG overlays and GeoJSON |

The optional research steps run with `--with-optional`: the component ablations write `reports/ablation_uncertainty.md`.

**Application start** (`docker compose up`):
1. `ArtefactStore` loads every artefact once. If any is missing, the API exits with a message telling you to run step 1.
2. nginx serves the built UI and proxies `/api` to FastAPI.

**User clicks a cell:**
1. The UI calls `GET /explain?lat&lon`.
2. `services.locate` converts the point from EPSG:4283 to EPSG:3577 and finds the cell.
3. `services.explain` returns the score, percentile, the four components, the top 3 drivers (`src/explanations/drivers.py`), coverage flags and GA's read-only reference values.

**User asks for targets:** `GET /targets?n&min_km_from_known` calls `services.targets`. It walks cells in score order, skips offshore cells and cells closer than `min_km_from_known` to a known deposit, and enforces 20 km spacing (`default_min_separation_km`). The distance filter is applied after scoring and is never a feature.

**User asks the analyst:** `POST /ask` calls `Analyst.ask` in `src/analyst/service.py`:
1. **Policy guard** (`router.guard`). Drilling, tenure, price, probability and override questions get a deterministic refusal.
2. **Clarification.** A cell question with no location gets "Which location do you mean?".
3. **LLM tool loop.** Groq or Ollama calls tools from `src/analyst/tools.py`, for at most `max_tool_rounds` rounds (configs/analyst.yaml).
4. **Grounding** (`GroundingValidator`). Every number in the answer must match a tool result, and labels must match the kind of value.
5. **Rewrite or fall back.** A failing draft gets one rewrite with the failed claims as feedback. If it still fails, or the LLM errors, the deterministic provider answers from the same tools.
6. **Withhold.** If even that answer is ungrounded, nothing is shown.

## 4. Important files

| File | Responsibility | Important functions | Why it matters |
|---|---|---|---|
| `scripts/run_all.py` | single pipeline entry point | `STEPS`, `OPTIONAL`, `select_steps` | defines core vs optional work |
| `src/preprocessing/grid.py` | locked 2 km grid | `build_grid_spec`, `build_grid_table` | all distances in metres (EPSG:3577) |
| `src/preprocessing/labels.py` | IOCG positives | `strict_mask`, `snap_to_cells`, `build_labels` | labels come from `configs/deposit_classes.yaml` only |
| `src/features/build_features.py` | per-cell features | `warp_to_grid`, `build_feature_table` | the layer → component map lives in `configs/features.yaml` |
| `src/features/layer_audit.py` | leakage rule 6 | `classify_inventory` | GA potential maps can never become features |
| `src/models/baseline.py` | label-free baseline | `fuzzy_or`, `compute_baseline` | the served score |
| `src/models/spatial_cv.py` | spatial CV | `block_ids`, `assign_folds`, `make_splits`, `background_mask` | 50 km blocks, 10 km buffer |
| `src/models/pu_logistic.py` | PU models | `fit_model`, `select_C`, `cross_validated_scores`, `PUBaggingLR` | everything fitted inside the training fold |
| `src/models/evaluate.py` | metrics | `positive_ranks`, `capture_from_ranks`, `success_curve`, `block_bootstrap` | tie-aware capture and AUC |
| `src/models/selection.py` | model selection | `select_model` | rule written before the results; baseline stays served |
| `src/explanations/baseline_attrib.py` | exact baseline attribution | `component_deductions`, `layer_points` | contributions sum exactly to the score |
| `src/explanations/ml_attrib.py` | ML attribution | `linear_contributions`, `ensemble_integrated_gradients` | exact for linear models and the PU ensemble |
| `src/api/services.py` | business logic | `locate`, `cell`, `explain`, `targets`, `meta`, `models` | one source of truth for REST, analyst and MCP |
| `src/api/main.py`, `schemas.py` | HTTP + typed schemas | routes `/health /meta /cell /explain /targets /models /layers /ask` | validation, 422/404/503 |
| `src/analyst/service.py` | analyst orchestration | `Analyst.ask`, `_ask_llm`, `_needs_location` | the grounded-answer pipeline |
| `src/analyst/grounding.py` | number checking | `GroundingValidator.check`, `mislabels`, `wording` | unsupported numbers never reach the user |
| `src/analyst/tools.py` | analyst tools | `Toolbox` (`explain_cell`, `get_targets`, `get_metadata`, …) | thin wrappers over `services` |
| `src/mcp_server.py` | MCP server | `ask_analyst` and the data tools | same services, MCP protocol |
| `frontend/src/App.tsx` | UI composition | `App` | map, panels, targets, analyst |
| `frontend/src/api/client.ts` | typed API client | `getExplanation`, `getTargets`, `askAnalyst` | generated types from `openapi.json` |

## 5. Important algorithms in plain language

- **Geological baseline.**
  - Each GA layer is already scaled to 0–1 evidence.
  - Within a criterion we take the best sub-class; within a component, a fuzzy OR of its criteria.
  - The four components (source, energy, pathway, deposition) are combined by a geometric mean, so one missing ingredient pulls the score down. That is the mineral-system idea: all four are needed.
  - Components are clipped at ε = 0.01, so a zero cannot erase the other evidence.
  - Because log(score) is a sum of component logs, contributions add up exactly.
- **PU learning.**
  - Known deposits are positives. Every other cell is *unlabelled*, not negative, because undiscovered deposits are among them.
  - Training uses positives against background cells more than 10 km from any training positive, with class weights balancing the two.
  - PU bagging averages 20 such models, each on a different background sample.
- **Spatial cross-validation.**
  - The map is cut into 50 km blocks, and blocks, not cells, are assigned to 5 folds.
  - Training cells within 10 km of the test fold are dropped (the buffer).
  - Neighbouring cells look alike, so random CV would test on near-copies of training cells; the random-CV contrast in `reports/validation.md` shows that optimism.
- **Capture rate.** Rank all cells by score: capture@10 is the share of known deposit cells inside the top 10 % of the area. Ties are counted at their expected value. AUC is reported too but is biased, because unlabelled cells aren't true negatives.
- **Integrated gradients (PU bagging).**
  - Each member is linear after imputation and scaling, so the attribution along a path from a fixed reference cell (the median of all cells) reconstructs the ensemble's log-odds exactly.
  - Contributions are summed per component.
- **Target selection.** Highest scores first, offshore excluded, at least 20 km apart, optionally at least N km from any known deposit. Deposits only filter afterwards; they are never an input.
- **LLM tool calling.** The model sees tool schemas, calls them, and receives JSON results. It must answer only from those results.
- **Numerical grounding.**
  - Every number in the answer is extracted and must match a tool value within the precision shown (fractions may be shown as %).
  - A number called a "score", "percentile" or "AUC" must match a value of that kind.
  - Numbers from earlier answers in the conversation are not evidence.

## 6. How to extend

| Change | Where |
|---|---|
| Add a geological feature | Add the layer to `configs/features.yaml` under its component (layer, criterion, scaling, missing rule). Re-run `run_all.py --only layer_audit features baseline ...`. `tests/test_layer_audit.py` will refuse a GA potential or deposit-derived layer. |
| Add a model | Add a `kind` to `fit_model` in `src/models/pu_logistic.py`, then to `run_cv([...])` and `methods` in `scripts/train_evaluate.py`. It is evaluated on the same folds automatically. Serving it requires the selection rule (`docs/model_selection_protocol.md`). |
| Add an API endpoint | Business logic in `src/api/services.py`, a typed model in `schemas.py`, a route in `main.py`, a test in `tests/test_api.py`. Then `python scripts/export_openapi.py` and `npm run gen:api` for the UI types. |
| Add an analyst tool | Add a method and a `Tool(...)` entry in `src/analyst/tools.py` (call a `services` function). A deterministic route in `router.py` is optional. Add a grounding test if it returns new kinds of numbers. |
| Add a map layer | Render it in `scripts/render_layers.py` (PNG + bounds). It appears in `/layers`. Add a toggle label in `frontend/src/components/LayerControls.tsx`. |
| Add a test | `tests/test_<area>.py`. Data-dependent tests use the built artefacts and skip when they are missing. Mocked LLM tests live in `tests/test_groq_provider.py` and `tests/test_analyst_agent.py`. |
