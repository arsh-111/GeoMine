# Phase 3 validation (spatial block CV)

25 positive cells (28 strict IOCG deposits) in 12 positive 50 km blocks; 5 folds with positives per fold [5, 5, 5, 5, 5]; 10 km buffer between train and test. Unlabelled cells are background, not negatives, so AUC is biased (undiscovered deposits sit in the background); **capture @ area is the primary metric.** Pooled out-of-fold metrics use within-fold percentiles for every method (same folds, same positives). 95 % CIs: 2000 block-bootstrap resamples of positive blocks. Scores are relative rankings, not probabilities.

**GA caveat:** GA's maps were built with knowledge of deposit locations - an optimistic reference, not a like-for-like competitor. They are never model inputs.

## Headline (pooled out-of-fold)

| method | n_pos_cells | auc | auc_ci | capture@5 | capture@5_ci | capture@10 | capture@10_ci | capture@20 | capture@20_ci |
|---|---|---|---|---|---|---|---|---|---|
| baseline | 25 | 0.904 | [0.80, 0.96] | 0.6 | [0.23, 0.83] | 0.72 | [0.41, 0.91] | 0.76 | [0.50, 0.91] |
| model_A | 25 | 0.826 | [0.58, 0.98] | 0.72 | [0.41, 0.92] | 0.8 | [0.52, 1.00] | 0.8 | [0.52, 1.00] |
| model_B | 25 | 0.933 | [0.86, 0.97] | 0.64 | [0.29, 0.86] | 0.76 | [0.50, 0.91] | 0.84 | [0.61, 0.97] |
| GBDT | 25 | 0.92 | [0.80, 0.98] | 0.68 | [0.33, 0.90] | 0.76 | [0.44, 0.96] | 0.88 | [0.65, 1.00] |
| model_PUBAG | 25 | 0.87 | [0.69, 0.98] | 0.68 | [0.33, 0.89] | 0.8 | [0.52, 1.00] | 0.8 | [0.52, 1.00] |
| GA_comprehensive | 25 | 0.881 | [0.77, 0.94] | 0.48 | [0.00, 0.77] | 0.6 | [0.20, 0.87] | 0.774 | [0.50, 0.92] |
| GA_coverage | 25 | 0.788 | [0.68, 0.90] | 0.36 | [0.10, 0.74] | 0.36 | [0.10, 0.74] | 0.48 | [0.25, 0.80] |

## Paired differences (same bootstrap resamples)

| comparison | metric | estimate | lo | hi | p_diff_le_0 |
|---|---|---|---|---|---|
| model_A - baseline | auc | -0.078 | -0.292 | 0.079 | 0.798 |
| model_A - baseline | capture@5 | 0.12 | 0.0 | 0.333 | 0.034 |
| model_A - baseline | capture@10 | 0.08 | -0.148 | 0.35 | 0.292 |
| model_A - baseline | capture@20 | 0.04 | -0.208 | 0.316 | 0.422 |
| model_A - GA_comprehensive | auc | -0.055 | -0.289 | 0.129 | 0.646 |
| model_A - GA_comprehensive | capture@5 | 0.24 | -0.069 | 0.636 | 0.088 |
| model_A - GA_comprehensive | capture@10 | 0.2 | -0.174 | 0.667 | 0.194 |
| model_A - GA_comprehensive | capture@20 | 0.026 | -0.269 | 0.333 | 0.444 |
| model_A - GA_coverage | auc | 0.038 | -0.159 | 0.178 | 0.344 |
| model_A - GA_coverage | capture@5 | 0.36 | -0.118 | 0.718 | 0.096 |
| model_A - GA_coverage | capture@10 | 0.44 | 0.0 | 0.75 | 0.027 |
| model_A - GA_coverage | capture@20 | 0.32 | -0.056 | 0.594 | 0.067 |
| model_B - baseline | auc | 0.029 | 0.011 | 0.061 | 0.0 |
| model_B - baseline | capture@5 | 0.04 | 0.0 | 0.15 | 0.375 |
| model_B - baseline | capture@10 | 0.04 | 0.0 | 0.136 | 0.358 |
| model_B - baseline | capture@20 | 0.08 | 0.0 | 0.222 | 0.118 |
| model_A - model_B | auc | -0.107 | -0.337 | 0.049 | 0.895 |
| model_A - model_B | capture@5 | 0.08 | 0.0 | 0.263 | 0.121 |
| model_A - model_B | capture@10 | 0.04 | -0.208 | 0.316 | 0.422 |
| model_A - model_B | capture@20 | -0.04 | -0.333 | 0.227 | 0.664 |
| GBDT - model_A | auc | 0.094 | -0.008 | 0.267 | 0.056 |
| GBDT - model_A | capture@5 | -0.04 | -0.222 | 0.087 | 0.818 |
| GBDT - model_A | capture@10 | -0.04 | -0.16 | 0.0 | 1.0 |
| GBDT - model_A | capture@20 | 0.08 | 0.0 | 0.286 | 0.343 |
| model_PUBAG - baseline | auc | -0.035 | -0.187 | 0.082 | 0.668 |
| model_PUBAG - baseline | capture@5 | 0.08 | 0.0 | 0.235 | 0.11 |
| model_PUBAG - baseline | capture@10 | 0.08 | -0.148 | 0.35 | 0.292 |
| model_PUBAG - baseline | capture@20 | 0.04 | -0.208 | 0.316 | 0.422 |
| model_PUBAG - model_A | auc | 0.044 | -0.003 | 0.14 | 0.097 |
| model_PUBAG - model_A | capture@5 | -0.04 | -0.16 | 0.0 | 1.0 |
| model_PUBAG - model_A | capture@10 | 0.0 | 0.0 | 0.0 | 1.0 |
| model_PUBAG - model_A | capture@20 | 0.0 | 0.0 | 0.0 | 1.0 |
| model_PUBAG - GA_comprehensive | auc | -0.011 | -0.182 | 0.129 | 0.521 |
| model_PUBAG - GA_comprehensive | capture@5 | 0.2 | -0.1 | 0.571 | 0.132 |
| model_PUBAG - GA_comprehensive | capture@10 | 0.2 | -0.174 | 0.667 | 0.194 |
| model_PUBAG - GA_comprehensive | capture@20 | 0.026 | -0.269 | 0.333 | 0.444 |
| baseline - GA_comprehensive | auc | 0.023 | -0.023 | 0.081 | 0.175 |
| baseline - GA_comprehensive | capture@5 | 0.12 | -0.182 | 0.444 | 0.274 |
| baseline - GA_comprehensive | capture@10 | 0.12 | -0.174 | 0.459 | 0.258 |
| baseline - GA_comprehensive | capture@20 | -0.014 | -0.128 | 0.115 | 0.67 |
| baseline - GA_coverage | auc | 0.116 | -0.062 | 0.235 | 0.082 |
| baseline - GA_coverage | capture@5 | 0.24 | -0.368 | 0.645 | 0.232 |
| baseline - GA_coverage | capture@10 | 0.36 | -0.211 | 0.727 | 0.108 |
| baseline - GA_coverage | capture@20 | 0.28 | -0.25 | 0.605 | 0.143 |

GBDT rule: kept only if the paired capture@10 difference vs Model A has CI lower bound > 0. Result: -0.040 [-0.160, +0.000] -> **not kept (negative result)**.

## Sensitivity and contrast

| method | n_pos_cells | auc | capture@5 | capture@10 | capture@20 |
|---|---|---|---|---|---|
| model_A (25 km buffer) | 25 | 0.576 | 0.2 | 0.36 | 0.44 |
| model_B (25 km buffer) | 25 | 0.67 | 0.36 | 0.4 | 0.52 |
| model_PUBAG (25 km buffer) | 25 | 0.694 | 0.32 | 0.4 | 0.6 |
| model_A (RANDOM CV, contrast) | 25 | 0.969 | 0.8 | 0.92 | 0.96 |
| model_B (RANDOM CV, contrast) | 25 | 0.934 | 0.72 | 0.76 | 0.88 |
| model_PUBAG (RANDOM CV, contrast) | 25 | 0.972 | 0.8 | 0.92 | 0.96 |
| model_PUBAG nested C (inner spatial CV) | 25 | 0.891 | 0.76 | 0.8 | 0.88 |
| model_PUBAG C=0.01 (EXPLORATORY) | 25 | 0.9 | 0.72 | 0.84 | 0.88 |
| model_PUBAG C=0.1 (EXPLORATORY) | 25 | 0.887 | 0.72 | 0.8 | 0.84 |
| model_PUBAG C=10.0 (EXPLORATORY) | 25 | 0.865 | 0.68 | 0.8 | 0.8 |

Random CV is a **contrast only**: cells of the same deposit cluster fall in train and test, so the gap to spatial CV shows how optimistic non-spatial validation would be.

## Leave-one-district-out transfer (extra test)

| test_district | n_test_pos | n_train_pos | A_auc | A_capture@10 | B_auc | B_capture@10 | PUBAG_auc | PUBAG_capture@10 | baseline_auc | baseline_capture@10 | GA_comprehensive_auc | GA_comprehensive_capture@10 | GA_coverage_auc | GA_coverage_capture@10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Tennant Creek (west) | 15 | 10 | 0.367 | 0.0 | 0.937 | 0.733 | 0.401 | 0.0 | 0.965 | 0.891 | 0.955 | 0.867 | 0.825 | 0.267 |
| Cloncurry-Mount Isa (east) | 10 | 15 | 0.243 | 0.0 | 0.758 | 0.0 | 0.289 | 0.0 | 0.803 | 0.5 | 0.774 | 0.318 | 0.932 | 0.9 |

## Folds (Model A, 10 km buffer)

| n_train_pos | n_background | C | fold | n_test | n_test_pos | buffer_removed_cells | buffer_removed_pos |
|---|---|---|---|---|---|---|---|
| 14 | 129499 | 0.03 | 0 | 38192 | 5 | 23256 | 6 |
| 18 | 125748 | 0.001 | 1 | 38562 | 5 | 26240 | 2 |
| 19 | 127009 | 0.03 | 2 | 38223 | 5 | 25618 | 1 |
| 18 | 128188 | 0.001 | 3 | 38592 | 5 | 24096 | 2 |
| 10 | 127759 | 1.0 | 4 | 38149 | 5 | 25198 | 10 |

With the 25 km buffer:

| n_train_pos | n_background | C | fold | n_test | n_test_pos | buffer_removed_cells | buffer_removed_pos |
|---|---|---|---|---|---|---|---|
| 4 | 93322 | 10.0 | 0 | 38192 | 5 | 59926 | 16 |
| 14 | 82600 | 1.0 | 1 | 38562 | 5 | 69592 | 6 |
| 15 | 86786 | 0.03 | 2 | 38223 | 5 | 66054 | 5 |
| 14 | 89652 | 1.0 | 3 | 38592 | 5 | 62968 | 6 |
| 3 | 88037 | 10.0 | 4 | 38149 | 5 | 65295 | 17 |

## Per-fold metrics (spread)

| method | fold | auc | n_pos | capture@5 | capture@10 | capture@20 |
|---|---|---|---|---|---|---|
| baseline | 0 | 0.997 | 5 | 1.0 | 1.0 | 1.0 |
| baseline | 1 | 0.994 | 5 | 1.0 | 1.0 | 1.0 |
| baseline | 2 | 0.858 | 5 | 0.6 | 0.6 | 0.6 |
| baseline | 3 | 0.798 | 5 | 0.2 | 0.236 | 0.4 |
| baseline | 4 | 0.869 | 5 | 0.2 | 0.8 | 0.8 |
| model_A | 0 | 0.998 | 5 | 1.0 | 1.0 | 1.0 |
| model_A | 1 | 0.998 | 5 | 1.0 | 1.0 | 1.0 |
| model_A | 2 | 0.919 | 5 | 0.6 | 0.8 | 0.8 |
| model_A | 3 | 0.601 | 5 | 0.4 | 0.6 | 0.6 |
| model_A | 4 | 0.614 | 5 | 0.6 | 0.6 | 0.6 |
| model_B | 0 | 0.997 | 5 | 1.0 | 1.0 | 1.0 |
| model_B | 1 | 0.994 | 5 | 1.0 | 1.0 | 1.0 |
| model_B | 2 | 0.914 | 5 | 0.6 | 0.6 | 0.8 |
| model_B | 3 | 0.862 | 5 | 0.2 | 0.4 | 0.6 |
| model_B | 4 | 0.895 | 5 | 0.2 | 0.8 | 0.8 |
| GBDT | 0 | 0.996 | 5 | 1.0 | 1.0 | 1.0 |
| GBDT | 1 | 0.997 | 5 | 1.0 | 1.0 | 1.0 |
| GBDT | 2 | 0.934 | 5 | 0.6 | 0.8 | 0.8 |
| GBDT | 3 | 0.759 | 5 | 0.4 | 0.6 | 0.6 |
| GBDT | 4 | 0.915 | 5 | 0.4 | 0.4 | 0.8 |
| model_PUBAG | 0 | 0.999 | 5 | 1.0 | 1.0 | 1.0 |
| model_PUBAG | 1 | 0.996 | 5 | 1.0 | 1.0 | 1.0 |
| model_PUBAG | 2 | 0.912 | 5 | 0.6 | 0.8 | 0.8 |
| model_PUBAG | 3 | 0.638 | 5 | 0.4 | 0.6 | 0.6 |
| model_PUBAG | 4 | 0.803 | 5 | 0.4 | 0.6 | 0.6 |
| GA_comprehensive | 0 | 0.992 | 5 | 1.0 | 1.0 | 1.0 |
| GA_comprehensive | 1 | 0.986 | 5 | 1.0 | 1.0 | 1.0 |
| GA_comprehensive | 2 | 0.695 | 5 | 0.0 | 0.0 | 0.6 |
| GA_comprehensive | 3 | 0.851 | 5 | 0.0 | 0.4 | 0.697 |
| GA_comprehensive | 4 | 0.882 | 5 | 0.4 | 0.6 | 0.6 |
| GA_coverage | 0 | 0.702 | 5 | 0.0 | 0.0 | 0.2 |
| GA_coverage | 1 | 0.779 | 5 | 0.0 | 0.0 | 0.2 |
| GA_coverage | 2 | 0.948 | 5 | 0.8 | 0.8 | 1.0 |
| GA_coverage | 3 | 0.734 | 5 | 0.6 | 0.6 | 0.6 |
| GA_coverage | 4 | 0.777 | 5 | 0.4 | 0.4 | 0.4 |

## Final Model A (all data; map product only)

C = 0.003 chosen by inner spatial CV (mean inner AUC per C: {0.001: 0.832, 0.003: 0.836, 0.01: 0.834, 0.03: 0.82, 0.1: 0.788, 1.0: 0.726, 10.0: 0.669}). Standardised coefficients (top 12 by magnitude; association, not geological causation):

| feature | coef_std |
|---|---|
| S6 | 3.13 |
| D1c | -1.568 |
| D3 | 1.432 |
| D1a | 1.385 |
| P4 | -1.238 |
| P2a | 1.231 |
| D1b | 1.066 |
| P3 | 1.029 |
| T3 | -1.0 |
| D2d | -0.889 |
| S5 | 0.657 |
| D2b | -0.567 |

Model B coefficients on log(component): {'source': 26.861, 'energy': 0.437, 'pathway': 0.31, 'deposition': 0.738}.

![success-rate curves](figures/success_rate_curves.png)

## Upgrade: PU bagging and model selection (docs/model_selection_protocol.md)

PU bagging: 20 members, each = all training positives + 20x as many PU-background rows (unlabelled cells > 10 km from every training positive, inside the training fold), sampled without replacement; member = Model A pipeline with fixed C = 1.0. Score = mean member log-odds (ranking value, not a probability).

### Split checks (outer folds)

| fold | shared_cells | shared_blocks | min_train_test_km | buffer_ok | n_train_pos | n_test_pos |
|---|---|---|---|---|---|---|
| 0 | 0 | 0 | 10.198 | True | 14 | 5 |
| 1 | 0 | 0 | 10.198 | True | 18 | 5 |
| 2 | 0 | 0 | 10.198 | True | 19 | 5 |
| 3 | 0 | 0 | 10.198 | True | 18 | 5 |
| 4 | 0 | 0 | 10.198 | True | 10 | 5 |

### PU bagging folds (training / test positives per fold)

| n_train_pos | n_background | C | fold | n_test | n_test_pos | buffer_removed_cells | buffer_removed_pos |
|---|---|---|---|---|---|---|---|
| 14 | 129499 | 1.0 | 0 | 38192 | 5 | 23256 | 6 |
| 18 | 125748 | 1.0 | 1 | 38562 | 5 | 26240 | 2 |
| 19 | 127009 | 1.0 | 2 | 38223 | 5 | 25618 | 1 |
| 18 | 128188 | 1.0 | 3 | 38592 | 5 | 24096 | 2 |
| 10 | 127759 | 1.0 | 4 | 38149 | 5 | 25198 | 10 |

### Primary metric: mean of per-fold ROC-AUC (95 % CI: paired block bootstrap)

| method | mean_fold_auc | mean_fold_auc_ci | fold_aucs | worst_fold_auc | capture@10 | n_pos | train_s |
|---|---|---|---|---|---|---|---|
| baseline | 0.903 | [0.79, 0.94] | 0.997, 0.994, 0.858, 0.798, 0.869 | 0.798 | 0.72 | 25 |  |
| model_A | 0.826 | [0.60, 0.98] | 0.998, 0.998, 0.919, 0.601, 0.614 | 0.601 | 0.8 | 25 | 334.6 |
| model_B | 0.932 | [0.85, 0.96] | 0.997, 0.994, 0.914, 0.862, 0.895 | 0.862 | 0.76 | 25 | 3.6 |
| model_PUBAG | 0.87 | [0.69, 0.97] | 0.999, 0.996, 0.912, 0.638, 0.803 | 0.638 | 0.8 | 25 | 7.1 |
| GA_comprehensive | 0.881 | [0.74, 0.93] | 0.992, 0.986, 0.695, 0.851, 0.882 | 0.695 | 0.6 | 25 |  |
| GA_coverage | 0.788 | [0.69, 0.91] | 0.702, 0.779, 0.948, 0.734, 0.777 | 0.702 | 0.36 | 25 |  |

### Protocol outcome

| candidate | delta_mean_fold_auc | ci_95 | failed_checks | qualifies |
|---|---|---|---|---|
| model_B | 0.029 | [+0.015, +0.071] | layer_level_attribution | False |
| model_A | -0.077 | [-0.279, +0.122] | min_improvement, ci_lower_above_zero, worst_fold_guard | False |
| model_PUBAG | -0.034 | [-0.185, +0.120] | min_improvement, ci_lower_above_zero, worst_fold_guard | False |

**Served model: `baseline`** (incumbent retained). Peak RSS of this run: 953 MB.

### Exploratory PU variants (results on outer folds were looked at; cannot select anything)

| variant | mean_fold_auc | worst_fold_auc | auc | n_pos | capture@5 | capture@10 | capture@20 |
|---|---|---|---|---|---|---|---|
| model_PUBAG (C=1, headline) | 0.87 | 0.638 | 0.87 | 25 | 0.68 | 0.8 | 0.8 |
| model_PUBAG nested C (inner spatial CV) | 0.891 | 0.616 | 0.891 | 25 | 0.76 | 0.8 | 0.88 |
| model_PUBAG C=0.01 (EXPLORATORY) | 0.9 | 0.653 | 0.9 | 25 | 0.72 | 0.84 | 0.88 |
| model_PUBAG C=0.1 (EXPLORATORY) | 0.887 | 0.617 | 0.887 | 25 | 0.72 | 0.8 | 0.84 |
| model_PUBAG C=10.0 (EXPLORATORY) | 0.865 | 0.678 | 0.865 | 25 | 0.68 | 0.8 | 0.8 |

Nested variant: C chosen per outer fold by inner spatial CV over training blocks only: [10.0, 0.003, 0.01, 0.03, 0.001].
