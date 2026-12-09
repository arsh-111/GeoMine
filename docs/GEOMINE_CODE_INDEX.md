# GeoMine — Code Index

A concise index of the important files, functions and classes. It covers commit `3eb9f2f`, branch
`upgrade/mlpipeline`. Line numbers refer to that commit. The detailed explanations are in
`docs/GEOMINE_SOURCE_OF_TRUTH.md`, which this document cites as "SoT §N".

**Use labels.**

| Label | Meaning |
|---|---|
| MP | mandatory pipeline |
| OP | optional pipeline |
| RT | runtime |
| T | tests |

## Pipeline scripts (`scripts/`)

| Script | Step | Main functions | Use |
|---|---|---|---|
| `run_all.py` | orchestrator | `STEPS` :25, `OPTIONAL` :45, `select_steps` :49, `main` :63 (subprocess per step; stops at the first failure) | MP |
| `download_data.py` | download | calls `src/ingestion/download.py` | MP |
| `smoke_test_gdal.py` | smoke | GDAL ≥ 3.7 check; opens a raster inside the gdb | MP |
| `inventory.py` | inventory | `--no-stats` in the pipeline; full statistics are optional | MP / OP |
| `layer_audit.py` | layer_audit | `classify_inventory`, `parse_ga_criteria`, `rule6_scan`, `compare_rasters` (S4 vs T1a; GA C vs S6/D3) | MP |
| `build_grid.py` | grid | `build_grid_spec`, `build_grid_table`, footprint check | MP |
| `build_labels.py` | labels | `build_labels`; writes the label parquets and `label_counts` | MP |
| `build_features.py` | features | `build_feature_table`, `validate_feature_table`, `footprint_fraction` | MP |
| `build_baseline.py` | baseline | `compute_baseline` | MP |
| `build_ga_reference.py` | ga_reference | `build_ga_reference` | MP |
| `train_evaluate.py` | train_evaluate | `load_tables` :75, `model_inputs` :96, `split_checks` :111, `pooled_ranks` :133, `per_fold_metrics` :138, `run_cv` :150, `district_transfer` :160, `main` :182, `fit_final_models` :444, `plot_success_curves` :466, `plot_folds`, `write_model_card`, `write_report`, `append_upgrade_report` | MP |
| `failure_analysis.py` | failure_analysis | `THRESHOLD = 80`; positives below p80 out of fold | MP |
| `stretch_uncertainty_ablation.py` | uncertainty / ablations | 55 Model A refits (`--uncertainty-only`); component ablations (full run) | MP / OP |
| `baseline_sensitivity.py` | baseline_sensitivity | formulation and S4/T1a variants on the same folds | MP (exploratory) |
| `build_explanations.py` | explanations | `validation_block` :62, `main` :101 (identity checks, cell table, manifest) | MP |
| `render_layers.py` | layers | `layer_specs` :41, `grid_array` :147, `warp_to_mercator` :153, `colourise` :182, `legend` :195, `main` :219 | MP |
| `export_openapi.py` | utility | writes `frontend/openapi.json` | dev |
| `probe_sea_boundary.py`, `render_report_html.py` | utility | diagnostics, report HTML | dev |

## `src/ingestion/`

| File | Functions | Use |
|---|---|---|
| `download.py` | `sha256_file`, `check_readable`, `download_one` | MP |
| `inventory.py` | `inventory_vectors`, `inventory_rasters`, `raster_record` | MP |
| `appendix_a.py` | `guess_header_row` :14, `describe_workbook` :24. Describes the workbook only; makes no decisions. | MP |

## `src/preprocessing/`

| File | Item | Line | Purpose |
|---|---|---|---|
| `grid.py` | `GridSpec` | 26 | frozen dataclass: CRS, cell, `x_min`, `y_max`, nrows, ncols, footprint |
| | `lonlat_to_xy` / `xy_to_lonlat` | 48 / 51 | pyproj transforms (`always_xy`) |
| | `rowcol_to_xy`, `xy_to_rowcol` | 63, 68 | cell centre ↔ index (floor; −1 outside) |
| | `is_valid` | 79 | the cell centre lies inside the footprint |
| | `cell_id`, `parse_cell_id` | 89, 93 | `c_{row}_{col}` |
| | `lonlat_to_cell`, `cell_to_lonlat`, `cell_bounds` | 99, 109, 117 | public cell API |
| | `footprint_xy`, `build_grid_spec`, `build_grid_table` | 137, 147, 170 | grid construction |
| `labels.py` | `LabelResult` | 23 | deposits, strict_cells, sensitivity_cells, counts, dropped, known_deposits |
| | `read_appendix_a`, `strict_mask`, `sensitivity_mask` | 35, 51, 66 | class rules |
| | `snap_to_cells`, `_cells`, `build_labels` | 80, 88, 101 | snapping, de-duplication, step counts |

## `src/features/`

| File | Item | Line | Purpose |
|---|---|---|---|
| `layer_audit.py` | `feature_entries` | 31 | flat list of the feature entries in `features.yaml` |
| | `classify_inventory` | 40 | every layer gets exactly one decision (else `ValueError`) |
| | `parse_ga_criteria`, `rule6_scan`, `compare_rasters` | 95, 125, 145 | GA criteria table; location-derivation scan; pixel comparison |
| `build_features.py` | `warp_to_grid` | 31 | `gdal.Warp` to the exact grid, average, NaN NoData |
| | `footprint_fraction` | 56 | share of each cell inside the footprint polygon |
| | `feature_column`, `build_feature_table`, `validate_feature_table`, `ml_feature_columns` | 67, 72, 106, 127 | build, check, 30 ML columns |
| `ga_reference.py` | `build_ga_reference` | 18 | `ga_`-prefixed GA potential columns (comparison only) |

## `src/models/`

| File | Item | Line | Purpose |
|---|---|---|---|
| `baseline.py` | `COMPONENTS`, `criterion_of`, `criterion_map`, `fuzzy_or`, `compute_baseline` | 24, 28, 36, 48, 54 | the served baseline |
| `spatial_cv.py` | `block_ids`, `assign_folds`, `fold_of_cells`, `within_distance` | 15, 21, 46, 50 | blocks, folds, distances |
| | `FoldSplit`, `make_splits`, `background_mask` | 59, 66, 78 | buffered splits, PU background |
| | `district_split`, `random_folds` | 87, 92 | contrasts |
| `pu_logistic.py` | `pipeline_a`, `pipeline_b`, `gbdt` | 40, 50, 56 | Model A, Model B, GBDT |
| | `PUBaggingLR` (`fit` :79, `member_scores` :92, `decision_function` :96, `disagreement` :99), `pubag` :104 | 70 | PU bagging |
| | `score`, `TrainContext`, `training_rows`, `select_C` | 109, 115, 127, 133 | shared training logic |
| | `fit_model`, `_fit_and_score`, `cross_validated_scores` | 163, 191, 197 | per-fold fit; **parallel** outer CV |
| `evaluate.py` | `positive_ranks`, `capture_from_ranks`, `auc_from_ranks`, `capture_at`, `auc` | 20, 37, 43, 47, 51 | tie-aware metrics |
| | `success_curve`, `within_group_percentile`, `metric_row` | 55, 62, 69 | curves, pooling |
| | `block_bootstrap`, `paired_differences` | 76, 102 | confidence intervals |
| `selection.py` | `LAYER_LEVEL_ATTRIBUTION`, `per_positive_fold_u`, `mean_fold_auc`, `bootstrap_mean_fold_auc`, `select_model` | 16, 19, 31, 35, 50 | model-selection protocol |

## `src/explanations/`

| File | Item | Line | Purpose |
|---|---|---|---|
| `baseline_attrib.py` | `component_deductions`, `floor_score`, `component_gains`, `layer_points` | 35, 45, 50, 62 | exact baseline attributions |
| `ml_attrib.py` | `linear_contributions`, `ensemble_integrated_gradients`, `to_components` | 19, 32, 55 | exact ML attributions |
| `coverage.py` | `LEVELS`, `DATA_FLAGS`, `MODEL_FLAGS`, `INFO_FLAGS`, `offshore_mask`, `thin_layers`, `confidence`, `build_flags` | 23–26, 29, 37, 53, 61 | coverage and confidence |
| `drivers.py` | `Driver`, `layer_catalogue`, `top_drivers`, `one_line_reason`, `reliability_reasons` | 18, 26, 38, 67, 78 | plain-language drivers |

## `src/api/`

| File | Item | Line | Purpose |
|---|---|---|---|
| `main.py` | `create_app` (`lifespan` :36, `store_dep` :54, `parse_bbox` :64, `not_in_grid` :79) | 34 | app factory |
| | routes `/health` :85, `/meta` :96, `/cell` :100, `/explain` :104, `/models` :122, `/targets` :137, `/layers` :149–182, `/ask` :184; module-level `app` :204 | | REST endpoints |
| `schemas.py` | `Components`, `Driver`, `Coverage`, `CellSummary`, `Decomposition`, `EnsembleDisagreement`, `MLExplanation`, `Uncertainty`, `MLBlock`, `GAModel`, `GAReference`, `Reference`, `Explanation`, `Target`, `TargetsResponse`, `Health`, `Meta`, `ModelInfo`, `ModelsResponse`, `LayerInfo`, `AskContext`, `AskTurn`, `AskRequest`, `ToolCallTrace`, `AskResponse`, `INTERPRETATION` | 15–312 | Pydantic contracts |
| `services.py` | `ATTRIBUTION`, `NotInGrid` | 13, 20 | constants and error |
| | `locate`, `cell`, `drivers_for`, `has_pubag`, `pubag_drivers`, `pubag_explanation`, `explain` | 49–170 | cell logic |
| | `targets`, `targets_geojson`, `meta`, `MODEL_TEXT`, `models`, `feature_importance` | 173–372 | targets, metadata, models |
| `store.py` | `REQUIRED` | 18 | required artefacts |
| | `ArtefactStore` (`ready`, `_load` :55, `order` :68, `pubag_order` :76, `locate` :95) | 27 | artefact loading |

## `src/analyst/`

| File | Item | Line | Purpose |
|---|---|---|---|
| `service.py` | `AnalystUnavailable`, `_LlmOutcome`, `Settings.from_env` | 37, 42, 57/72 | settings and errors |
| | `Analyst` (`_llm` :116, `_check` :154, `_feedback` :164, `_attempt` :181, `_needs_location` :194, `_ask_llm` :201, `ask` :240) | 97 | orchestration |
| `router.py` | `guard` :65, `find_places`, `find_zones`, `find_coordinates`, `find_count`, `find_km`, `locate` :135, `route` :152 | | rule-based routing |
| `tools.py` | `ToolError`, `ToolCall`, `Tool` | 26, 31, 50 | tool plumbing |
| | `Toolbox` (`_build` :84, `call` :199, `_latlon` :217, the 10 tools :238–503) | 67 | analyst tools |
| | `citations` | ~507 | map citations from tool results |
| `grounding.py` | `extract_numbers` :87, `payload_numbers` :111, `keyed_numbers` :133 | | number extraction |
| | `GroundingValidator` (`_supported` :164, `wording` :171, `mislabels` :183, `check` :199) | 152 | grounding checks |
| `providers/base.py` | `ProviderError`, `ProviderAnswer`, `LLMProvider` | | interface |
| `providers/deterministic.py` | `DeterministicProvider.answer` :43, `answer_guard` :61, one `_<intent>` renderer per intent :117–371 | | rule-based provider |
| `providers/groq.py` | `parse_duration` :34, `GroqProvider` (`_wait_for` :89, `_note_budget` :97, `_chat` :106, `parse_calls` :172, `answer` :187, `revise` :201, `_loop` :210) | 50 | Groq provider |
| `providers/ollama.py` | `history_messages` :28, `system_prompt` :37 (shared with Groq), `OllamaProvider` (prompt/native tool modes) | | Ollama provider |

## Other files

| File | Content |
|---|---|
| `src/mcp_server.py` | `mcp = FastMCP("geomine")` :29; `_store`, `_analyst` (cached); `_tool`; 10 `@mcp.tool()` functions :59–135; `main` :138 |
| `src/utils/config.py` | `REPO_ROOT`, `REPORTS_DIR`, `load_yaml(name)` |
| `src/utils/report.py` | `md_table` |
| `eval/run_eval.py` | `check` (per-question criteria), `guard_probe`, `run(provider, pause_s)`, `transcript` |
| `eval/questions.yaml` | the 10 primary questions and secondary paraphrases |

## Frontend (`frontend/src/`)

| File | Exports | Purpose |
|---|---|---|
| `main.tsx` | – | React root |
| `App.tsx` | `App` | composition and state: health, layers, deposits, base layer, overlays, targets, selection, flyTo, tabs |
| `api/client.ts` | `getHealth`, `getLayers`, `getExplanation`, `getTargets`, `getDeposits`, `askAnalyst`, `layerImageUrl`, `ApiError`, types | the only backend access |
| `api/schema.d.ts` | – | generated from `openapi.json` |
| `state/selection.ts` | `selectionReducer`, `initialSelection` | explanation state machine |
| `components/MapView.tsx` | `MapView` | MapLibre map, image sources, deposits, click and Enter picking, flyTo |
| `components/ExplainPanel.tsx` | `ExplainPanel` | the explanation UI |
| `components/TargetList.tsx` | `TargetList` | target search and list |
| `components/AskPanel.tsx` | `AskPanel`, `PRESETS`, `MAX_HISTORY = 6`, `historyOf` | analyst chat |
| `components/LayerControls.tsx` | `LayerControls`, `LAYER_LABELS` | layer controls |
| `components/Legend.tsx` | `Legend` | map legend |
| `components/Tabs.tsx` | `Tabs` | tab widget |
| `components/Footer.tsx` | `Footer` | attribution footer |
| `lib/legend.ts` | `parseLegend`, `BASE_LAYERS`, `OVERLAY_LAYERS` | legend parsing and layer lists |
| `lib/format.ts` | `RANKING_NOTE`, `errorMessage`, `fmtCoord` | formatting helpers |
| `lib/answer.tsx` | `AnswerText`, `parseBlocks` | renders analyst answers |

## Configuration (`configs/`)

| File | What lives there |
|---|---|
| `data_sources.yaml` | URLs, hashes, study area, licence |
| `grid.yaml` | CRS, 2 km cell, footprint, diagnostic points |
| `deposit_classes.yaml` | strict, excluded and sensitivity classes |
| `features.yaml` | 31 layers, audit decisions, baseline settings, `ml.drop_duplicates` |
| `cv.yaml` | seed, blocks, folds, buffer, background, model settings, PU bagging, selection thresholds |
| `explanations.yaml` | drivers, coverage thresholds, targets, overlay resolution |
| `places.yaml` | named places, zones, offshore polygon |
| `analyst.yaml` | grounding, guard, Ollama, aliases, policy notes, Groq, agent settings |
