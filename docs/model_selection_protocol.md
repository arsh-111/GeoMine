# Model-selection protocol (ML pipeline upgrade)

**Status:** written on 2026-12-07 and committed *before* the upgrade experiments (PU bagging, baseline
variants) were run. It is **not independently pre-registered**: the Phase 3 results (baseline, Models A/B,
GBDT, GA maps) and the audit's exploratory PU-bagging numbers (notebook variant: mean-fold AUC 0.881;
app-pipeline variant with C=0.003 chosen on all data: 0.904) had already been seen when it was written.
Thresholds live in `configs/cv.yaml` (`selection:`) and are applied mechanically by
`src/models/selection.py`. They must not be edited after the experiments are run; any later change has to be
a new, dated protocol version reported side by side with this one.

## 1. What is being decided

Which score the application serves as its primary map, cell score and target ranking. The **incumbent** is
the label-free geological baseline. Candidates: Model B, Model A and PU bagging (`model_PUBAG`). GBDT is not a
candidate (rejected in Phase 3; no exact layer-level attribution). Every candidate that is not selected stays
available as a labelled comparison model.

## 2. Mandatory validity conditions (all must hold; otherwise the candidate is ineligible)

1. Evaluated on the common framework: same 191,718-cell grid, same 25 strict positive cells, same 5 outer
   spatial folds (50 km blocks), same 10 km train/test buffer, same metric code.
2. Everything fitted (imputer, scaler, model, bag sampling, any hyperparameter choice) uses only the outer
   training fold (tests: `tests/test_pu_training.py`, `tests/test_pu_bagging.py`).
3. No GA potential map, no deposit-derived layer among the inputs (`tests/test_features.py`,
   `tests/test_pu_training.py`).
4. All 25 positive cells evaluated (none dropped).
5. **Explainability:** exact *layer-level* contributions that reconstruct the served value (CLAUDE.md §8;
   acceptance Q5 needs a layer and its component). Baseline: exact log decomposition. Model A: coefficient x
   standardised feature. PU bagging: integrated gradients from a declared reference cell, averaged over the
   members (exact for linear members). Model B takes the four component scores as inputs, so it has
   component-level but no layer-level attribution and is **ineligible as the served score** (this property was
   known when the protocol was written).
6. Resources measured in the same pipeline run: candidate CV + final fit <= 600 s; peak RSS <= 8 GB.

## 3. Ranking metrics

* **Primary:** mean of the per-fold ROC-AUCs over the 5 outer folds (each fold ranks its own held-out cells).
  AUC is computed against *unlabelled* cells, which are not confirmed negatives, so it is a ranking statistic,
  not accuracy.
* **Secondary:** pooled capture rate at 10 % of area (within-fold percentiles), worst-fold AUC, capture at
  5 % / 20 %, success-rate curves (reported, not thresholded).

## 4. Decision rule (candidate replaces the incumbent only if ALL hold)

| Condition | Threshold |
|---|---|
| Improvement in mean-fold AUC | >= 0.02 |
| Paired block-bootstrap 95 % CI of that improvement (2,000 resamples of positive 50 km blocks) | lower bound > 0 |
| Pooled capture@10 change | >= -0.04 (no more than one positive cell lost) |
| Worst-fold AUC | >= incumbent worst-fold AUC - 0.05 |
| Validity conditions §2 | all hold |

**Tie-break:** if several candidates qualify, take the highest mean-fold AUC; any qualifying candidate within
0.02 of it that is simpler (order: baseline < Model B < Model A < PU bagging) is preferred.

**Retain the incumbent** whenever no candidate qualifies. A small numerical difference is not evidence of
superiority with 25 positive cells in 12 blocks.

## 5. Exploratory analyses (can never change the served score)

* PU-bagging C sensitivity (C = 0.01, 0.1, 10) evaluated on the outer folds.
* Baseline formulations (arithmetic mean, softened geometric mean) and the S4/T1a variants A/B/C.
  Earlier results for some of these were already seen (notebook), so they are exploratory by construction.
* The nested PU-bagging variant is held-out valid and is reported, but the declared headline PU model is the
  fixed C = 1 variant; the nested variant is not a separate candidate.

## 6. Outputs

`reports/validation.md` (section "Model selection"), `data/outputs/validation_meta.json` (`selection`), and the
model card `data/outputs/models/model_card.json`.
