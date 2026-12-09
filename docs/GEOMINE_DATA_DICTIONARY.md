# GeoMine — Data Dictionary

**Source.** Schemas were read from the existing artefacts and the code (commit `3eb9f2f`). Example values are
**actual** values for Cloncurry cell `c_374_399` unless marked otherwise.

**Conventions.**

| Convention | Meaning |
|---|---|
| "0–1" | GA value ÷ 1000, cell average |
| "pct" | regional percentile 0–100, computed as `rank(method="max", pct=True) × 100` over 191,718 cells |
| "log-odds" | a model decision-function value, used only as a ranking (not a probability) |

## 1. Feature columns (`data/processed/features.parquet`)

**Shape.** 191,718 rows. The table is in grid order.

**Columns.** `cell_id`, `row`, `col`, then 31 features, then `footprint_frac`.

**Features.** `S1b S2 S3a S3b S4 S5 S6 D1a D1b D1c D2a D2b D2c D2d D3 P1 P2a P2b P3 P4 T1a T1b1 T1b2 T1b3 T1b4
T1c1 T1c2 T1c3 T1c4 T2 T3`
- Type: float64 in [0, 1].
- Missing values: NaN occurs only in `D3` (696 cells) and `P3` (704 cells), the two `zero_is_missing` layers.
- `T1a` is identical to `S4`. The ML models drop `T1a`, so their ML list has 30 columns.
- Meanings, kinds and components are listed in SoT §4.5 (source: `configs/features.yaml`).

**Example row (`c_374_399`).**

| Feature | Value |
|---|---|
| S6 | 1.0 |
| D3 | 0.336 |
| P2a | 1.0 |
| P3 | 0.349 |
| P4 | 1.0 |
| T1b3 | 0.02473 |
| T1b4 | 0.11537 |
| all other features | 0 |
| `footprint_frac` | 1.0 |

**`features_meta.json` keys.**
- `columns`: per feature — layer, container, component, kind, resample=average, src_crs_declared,
  src_nodata, scale, duplicate_of.
- `ml_feature_columns`.
- `grid`.

## 2. Grid (`data/processed/grid.parquet`, `grid_meta.json`)

**`grid.parquet` columns.**

| Column | Type | Meaning |
|---|---|---|
| `cell_id` | str | `c_{row}_{col}` |
| `row`, `col` | int32 | row 0 is north |
| `x`, `y` | float | cell centre, EPSG:3577 metres |
| `lon`, `lat` | float | cell centre, EPSG:4283 |

**`grid_meta.json` (actual values).**

| Key | Value |
|---|---|
| `crs` | EPSG:3577 |
| `source_crs` | EPSG:4283 |
| `cell` | 2000 |
| `x_min` | 80000 |
| `y_max` | −1502000 |
| `nrows` | 434 |
| `ncols` | 479 |
| footprint lon | 132.794677734–141.514677734 |
| footprint lat | −21.69048584 to −14.18548584 |
| `n_cells_rectangle` | 207886 |
| `n_valid_cells` | 191718 |
| `footprint_check.status` | passed |
| `sea_mask` | null |

## 3. Labels

**`labels_strict.parquet`** has 25 rows; **`labels_sensitivity.parquet`** has 29 rows.

| Column | Meaning |
|---|---|
| `cell_id`, `row`, `col` | the positive cell |
| `n_deposits` | number of deposits in the cell |
| `deposits` | deposit names, joined with "; " |
| `source_rows` | 1-based Excel row numbers, joined with ";" |

Example row: `c_421_396`, n_deposits 2, `"SWAN; Mount Elliott (including Corbould and Corbould West)"`.

**`label_deposits.parquet`** holds every strict or sensitivity candidate deposit.
- Columns: `source_row`, `Deposit`, `ENO`, `Principal deposit group`, `Principal deposit type`, `Longitude`,
  `Latitude`, `set` (strict | sensitivity_only), `in_study_bbox`, `in_footprint`, `cell_id`.
- `cell_id` is null if the deposit was dropped.

**`known_deposits.parquet`** has 113 rows: all Appendix A deposits of any class that fall inside the valid grid.
- Columns: `source_row`, `deposit`, `eno`, `principal_group`, `principal_type`, `lon`, `lat`, `cell_id`,
  `strict_iocg`.
- **Use:** only the post-hoc target filter, distances and the map overlay.

**`reports/label_counts.csv`** has the columns `step`, `all_deposits`, `strict_iocg`, `sensitivity_only`.

## 4. Baseline (`data/outputs/baseline_scores.parquet`)

| Column(s) | Meaning | Example (`c_374_399`) |
|---|---|---|
| `crit_S1 … crit_T3` (16 criteria) | max over the sub-class layers | crit_S6 1.0, crit_D3 0.336, crit_P2 1.0, crit_P3 0.349, crit_P4 1.0, crit_T1 0.11537 |
| `raw_<comp>` | unclipped fuzzy-OR component value | raw_energy 0.336 |
| `comp_<comp>` | component clipped to [0.01, 1] | 1.0 / 0.336 / 1.0 / 0.11537 |
| `logcontrib_<comp>` | ¼·ln(comp), always ≤ 0 | energy −0.27266, deposition −0.53990 |
| `score` | baseline score, 1–100 | 44.3719 |
| `deduction_share_<comp>` | share of the total log deduction | energy 0.3356, deposition 0.6644 |
| `percentile` | regional percentile of the score | 91.3357 |

## 5. Validation artefacts

**`data/outputs/oof_scores.parquet`**

| Column(s) | Meaning |
|---|---|
| `cell_id`, `fold` (0–4), `block`, `label` (0/1), `random_fold` | identifiers and fold assignment |
| `oof_A`, `oof_B`, `oof_GBDT`, `oof_PUBAG` | out-of-fold log-odds, 10 km buffer |
| `oof25_A`, `oof25_B`, `oof25_PUBAG` | out-of-fold log-odds, 25 km buffer |
| `oofrandom_A`, `oofrandom_B`, `oofrandom_PUBAG` | random-CV contrast |

Example (`c_374_399`): fold 4, block 1400015, oof_A −3.139, oof_PUBAG 0.2155.

**`reports/validation_metrics.csv`**
- Columns: `method`, `n_pos_cells`, `auc`, `auc_ci`, `capture@5`, `capture@5_ci`, `capture@10`, `capture@10_ci`,
  `capture@20`, `capture@20_ci`.
- The CI columns are filled only for the headline methods.

**`reports/validation_folds.csv`** has the columns `method`, `fold`, `auc`, `n_pos`, `capture@5`, `capture@10`,
`capture@20`.

**`reports/validation_paired.csv`** has the columns `comparison`, `metric`, `estimate`, `lo`, `hi`,
`p_diff_le_0`.

**`data/outputs/validation_meta.json`** keys:
- `n_positive_cells` (25), `n_deposits` (28), `folds` (5), `block_km` (50), `buffer_km` (10);
- `model_A_C` (0.003), `gbdt_kept` (false);
- `headline`, `mean_fold_auc`, `fold_summary`;
- `selection` — with `selected`, `changed` and `candidates{delta_mean_fold_auc, ci, checks, qualifies}`;
- `served_model` ("baseline");
- `split_checks`, `pu_bagging`, `cv_seconds`, `peak_rss_mb`.

## 6. ML scores and models

**`data/outputs/ml_scores.parquet`**

| Column(s) | Meaning | Example (`c_374_399`) |
|---|---|---|
| `raw_A`, `raw_B`, `raw_PUBAG` | final-model log-odds | −0.0561, 1.3175, −0.0894 |
| `score_A`, `score_B`, `score_PUBAG` | regional percentiles | 93.94, 94.77, 93.51 |
| `pubag_std_logodds` | std of the 20 members' log-odds | 0.391 |
| `pubag_pct_std` | std of the members' percentiles | 1.116 |

**`data/outputs/models/`**
- `model_A.joblib` (Pipeline, C = 0.003) and `model_B.joblib` (Pipeline, C = 1).
- `model_PUBAG.joblib` (`PUBaggingLR`) with attributes `members_`, `bags_`, `feature_names_` (30 columns) and
  `reference_` (column medians).
- `model_card.json` keys: `created_utc`, `git_commit`, `library_versions`, `datasets`, `grid`, `labels`,
  `feature_schema`, `models`, `validation`, `selection`, `load`, `limitations`.

**`data/outputs/uncertainty.parquet`**
- Columns: `cell_id`, `pct_mean`, `pct_std`, `pct_p10_p90_width`, `top10_share`, `n_refits` (55).
- These summarise the Model A refits.

## 7. `data/outputs/cell_table.parquet` — the served table (160 columns)

| Group | Columns | Meaning |
|---|---|---|
| Identity and geometry | `cell_id row col lon lat x y` | grid |
| Coverage | `missing_layers` (comma str) | NaN zero_is_missing layers |
| | `thin_layers` (comma str) | coarse layers dominating the points |
| | `footprint_frac` | share of the cell inside the footprint |
| | `dist_iocg_km` | km to the nearest strict IOCG cell |
| | `dist_known_km` | km to the nearest of the 113 deposits |
| | `offshore` (bool) | inside the approximate Gulf polygon |
| Baseline | `score percentile` | served values |
| | `comp_<c>` | component values |
| | `ded_<c>` | deduction points |
| | `gain_<c>` | gain points |
| Per layer (31) | `pts_<L>` (float32) | baseline layer points |
| | `val_<L>` (float32) | raw 0–1 value |
| Model A / B | `pct_A pct_B` | percentiles |
| | `logit_A logit_B` | log-odds |
| | `A_<c>`, `B_<c>` | component contributions |
| Uncertainty | `pct_std` | Model A refit std |
| | `pct_p10_p90` | p10–p90 width |
| | `top10_share` | share of refits that place the cell in the regional top 10 % |
| PU bagging | `pct_PUBAG logit_PUBAG pubag_std_logodds pubag_pct_std` | scores and disagreement |
| | `PUBAG_<c>` | component IG |
| | `puc_<L>` (30) | layer IG, with the missing indicator folded in |
| GA reference (read-only) | `ga_IOCG_Final`, `ga_IOCG_Final_{S,D,P,T}_norm` | comprehensive model |
| | `ga_IOCG_C`, `ga_IOCG_C_{S,D,P,T}_norm` | consistently-mapped model |
| Flags | `flag_missing flag_thin flag_edge flag_far flag_unstable flag_disagree flag_offshore` | booleans |
| Confidence | `confidence` | high / medium / low |

**Identities held by every row** (maximum error stored in `manifest.json`):
- Σ`ded_*` = 100 − `score`
- 1.0 + Σ`pts_*` = `score`
- Σ`A_*` + intercept_A = `logit_A`
- Σ`B_*` + intercept_B = `logit_B`
- Σ`puc_*` + F(reference) = `logit_PUBAG`

## 8. Other runtime artefacts

**`manifest.json` keys:**
- `created_utc`
- `model_versions` — `baseline-363212d8`, `modelA-C0.003-07bff567`, `modelB-babcd3c3`,
  `modelPUBAG-C1-n20-cb5269cb`
- `primary_score` — "baseline"
- `floor_score` — 1.0
- `intercepts` — A −5.804, B −19.931, PUBAG −6.608
- `attribution` — method text for each model
- `identity_max_error` — at most 4.3e-14
- `n_cells` — 191718
- `confidence_counts` — high 30105, medium 92630, low 68983
- `flag_counts`
- `files` — sha256 of `cell_table.parquet`
- `validation` — the block served by `/meta`

**`failure_cases.json` keys:**
- `threshold_percentile` (80), `definition`, `n_positive_cells` (25), `n_failed` (9);
- `cells[]`, each with: `cell_id`, `deposits`, `lat`, `lon`, `pct_baseline`, `pct_A`, `pct_B`, `components`,
  `failed`, `reasons[]`.

**`layers/layers.json`** is a list of 11 layers:
- `score`;
- `component_{source,energy,pathway,deposition}`;
- `model_A`, `model_B`, `model_PUBAG`;
- `pubag_disagreement`, `uncertainty`, `confidence`.

Each layer has `name`, `title`, `description`, `url`, `bounds` [w, s, e, n], `coordinates` (TL, TR, BR, BL),
`width` 1044, `height` 961, `legend`, and `crs` "EPSG:3857 image, bounds in lon/lat".

**`layers/deposits.geojson`** is a FeatureCollection of 113 points with the properties `name`, `eno`,
`principal_group`, `principal_type`, `strict_iocg`, `cell_id`.

## 9. API schemas (`src/api/schemas.py`)

| Schema | Fields |
|---|---|
| `CellSummary` | `cell_id`, `lat`, `lon`, `score` (0–100), `percentile`, `components{source,energy,pathway,deposition}`, `confidence`, `model_version`, `interpretation` |
| `Explanation` | CellSummary + `top_drivers[str×3]`, `drivers[{kind,name,component,points,text}]`, `decomposition{floor_score, deductions, component_gains, layer_points{}, identity}`, `coverage{confidence, missing_layers, thin_layers, flags, reasons, footprint_frac, dist_known_iocg_km, dist_any_deposit_km, offshore}`, `ml{model_A, model_B, model_PUBAG: MLExplanation, uncertainty{refit_pct_std, refit_p10_p90_width, top10_share, note}, note}`, `reference{ga_potential{comprehensive, consistently_mapped: {final, components}}, note}`, `layer_values{L: float \| null}` |
| `MLExplanation` | `model_version`, `percentile`, `log_odds`, `intercept`, `component_contributions`, `attribution`, `feature_contributions?`, `top_drivers?`, `ensemble_disagreement?{member_logodds_std, member_percentile_std, note}` |
| `Target` | `rank`, `cell_id`, `lat`, `lon`, `score`, `percentile`, `confidence`, `dist_any_deposit_km`, `reason`, `top_drivers[]`, `model_percentile?` |
| `TargetsResponse` | `model`, `n_requested`, `n_returned`, `min_km_from_known`, `min_separation_km`, `bbox`, `include_offshore`, `ranking`, `targets[]`, `interpretation` |
| `Health` | `status` (ok \| degraded), `model_versions`, `llm_provider`, `missing_artefacts`, `detail` |
| `Meta` | `region`, `grid`, `crs`, `sources`, `model_versions`, `primary_score`, `validation`, `confidence_counts`, `attribution`, `interpretation` |
| `ModelsResponse` | `served_model`, `selection_rule`, `models[{name, version, role (served\|comparison\|experimental), description, attribution, validation, selection}]` |
| `LayerInfo` | `name`, `title`, `description`, `url`, `bounds`, `coordinates`, `width`, `height`, `legend` |
| `AskRequest` | `question` (1–1000 chars), `context?{lat, lon}`, `history[{question, answer ≤ 4000}]` |
| `AskResponse` | `answer`, `provider`, `requested_provider`, `fallback_used`, `fallback_reason`, `llm_model`, `regenerated`, `route`, `intent`, `grounded`, `grounding{grounded, numbers_checked, unsupported, wording_violations, mislabeled}`, `tool_calls[{name, args, ok, ms, error}]`, `citations[{label, cell_id, lat, lon}]`, `attempts[]`, `model_version`, `latency_ms` |

**Example: `GET /cell?lat=-20.7&lon=140.5`**

```json
{"cell_id": "c_374_399", "lat": -20.6979, "lon": 140.4941, "score": 44.37, "percentile": 91.34,
 "components": {"source": 1.0, "energy": 0.336, "pathway": 1.0, "deposition": 0.1154},
 "confidence": "high", "model_version": "baseline-363212d8",
 "interpretation": "Prospectivity score 0-100 is a relative ranking within this region ..., not a probability. ..."}
```

Values are rounded here; the API returns full floats.

## 10. Configuration keys most often needed

| Key | Value |
|---|---|
| `cv.yaml: seed` | 20261204 |
| `blocks.size_m` | 50000 |
| `folds.k` | 5 |
| `buffer_m` | 10000 |
| `background.exclusion_m` | 10000 |
| `model_a.C_grid` | [0.001, 0.003, 0.01, 0.03, 0.1, 1, 10] |
| `model_a.inner_folds` | 3 |
| `pu_bagging` | n_estimators 20, unlabelled_ratio 20, C 1.0 |
| `evaluation.bootstrap_reps` | 2000 |
| `features.yaml: baseline` | `epsilon` 0.01; equal `weights` |
| `explanations.yaml: coverage` | edge 0.9, thin share 0.75, far 100 km, unstable 15, disagree 30 |
| `explanations.yaml: targets` | default_n 10, max_n 50, separation 20 km |
| `analyst.yaml` | grounding constants, guard regexes, `groq.max_wait_s` 20, `agent.max_regenerations` 1 |
