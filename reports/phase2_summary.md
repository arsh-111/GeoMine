# Phase 2 — Features & Baseline: status (2026-12-04)

All numbers come from executed scripts (`feature_summary.md`, `baseline_summary.md`).

## Feature table (`data/processed/features.parquet`)
- 191,718 valid cells × 31 feature columns, plus `footprint_frac`. The ML feature list has 30 columns because `T1a` is dropped as a duplicate of `S4` (decision approved 2026-12-04).
- Each layer is resampled with GDAL `average` from the ~90 m EPSG:4283 rasters onto the 2 km EPSG:3577 grid.
  - Binary layers give the fraction of the cell covered.
  - Ordinal and continuous layers give the cell mean.
  - The resampling is checked against synthetic rasters with geometrically known answers (`tests/test_features.py`).
- Missing data: D3 is NaN in 696 cells and P3 in 704 (one zero block per layer; zeros are excluded from averages). No other layer has NaN; the build fails loudly if one does.
- 910 edge cells lie partly outside the footprint (minimum `footprint_frac` = 0.421).

## Label-free baseline (`data/outputs/baseline_scores.parquet`)
How the score is built (all a priori, nothing fitted to deposits):
1. Each criterion takes the max over its sub-classes.
2. Each component is the fuzzy OR of its criteria, clipped to [0.01, 1].
3. The score is S = 100·∏ c_i^{1/4}, with equal component weights.

The log decomposition is exact on the real data (max |error| = 0).

### Observed behaviour (reported, not tuned; rule 5)
| Observation | Evidence | Consequence |
|---|---|---|
| Deposition is the bottleneck | 86.8 % of cells at the ε floor; 62 % of the mean deduction | The score has a cliff: p90 = 33.5, p95 = 65.1. The baseline mostly ranks "any trap evidence present" |
| Pathway barely discriminates | Mean 0.78, 0 % of cells at the floor | The continuous AusREM P3 (non-zero everywhere except its single missing block) and AusLAMP P4 keep the fuzzy OR high everywhere |
| Source often saturates | AusLAMP S6 class 1000 sets source to 1 | Source discriminates mainly where S6 is low |
| Gulf (sea) cells | Scores 20–25 but percentiles 54–75 | AusLAMP saturates source and pathway over the sea; deposition (ε) keeps absolute scores low. This is the documented limitation |
| Land sanity check | Tennant Creek 85.1 (p97.9), Mount Isa 76.0 (p96.9), Cloncurry 44.4 (p91.3) | Plausible; not a validation. Validation against deposits is Phase 3, with spatial CV |

Phase 3 inputs: the ε sensitivity and component ablations (AI/ML stretch item 1) will quantify how much the deposition floor drives the ranking. Any change to the baseline design must stay label-free, or be fitted inside CV folds only.
