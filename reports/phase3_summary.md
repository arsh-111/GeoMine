# Phase 3 — ML model & spatial validation: status (2026-12-04)

All numbers come from executed scripts. Details: `validation.md`, `failure_analysis.md`, `ablation_uncertainty.md`.

## Setup
- 25 positive cells (28 strict IOCG deposits) in **two districts**: Tennant Creek (15 cells) and Cloncurry–Mount Isa (10 cells).
- 12 positive 50 km blocks, split into 5 folds with 5 positive cells each.
- 10 km train/test buffer; PU background = all unlabelled training cells more than 10 km from a training positive.
- Every method is evaluated on the same folds, using within-fold percentiles pooled across folds.
- 95 % CIs come from 2,000 resamples of positive blocks; paired differences use the same resamples.

## Headline (pooled out-of-fold, capture @ 10 % area is the primary metric)
| Method | Capture@10 [95 % CI] | Capture@5 | Capture@20 | AUC |
|---|---|---|---|---|
| Baseline (label-free) | 0.72 [0.41, 0.91] | 0.60 | 0.76 | 0.90 |
| Model A (LR, 30 layers) | 0.80 [0.52, 1.00] | 0.72 | 0.80 | 0.83 |
| Model B (LR on 4 components) | 0.76 [0.50, 0.91] | 0.64 | 0.84 | 0.93 |
| GBDT (not kept) | 0.76 [0.44, 0.96] | 0.68 | 0.88 | 0.92 |
| GA comprehensive* | 0.60 [0.20, 0.87] | 0.48 | 0.77 | 0.88 |
| GA consistently-mapped* | 0.36 [0.10, 0.74] | 0.36 | 0.48 | 0.79 |

\*GA's maps were built knowing where the deposits are, so they are an optimistic reference, not a like-for-like competitor.

## Honest findings
1. **No model is significantly better than the label-free baseline at capture@10.**
   - Model A − baseline: +0.08 [−0.15, +0.35].
   - Model B − baseline: +0.04 [0.00, +0.14]. Model B is the only method with a significantly higher AUC than the baseline (+0.029 [0.011, 0.061]).
   - GBDT − Model A: −0.04 [−0.16, 0.00], so it is reported as a negative result.
2. **Model A does not transfer between districts.** Trained on one district and tested on the other, its AUC is 0.37 (on Tennant Creek) and 0.24 (on Cloncurry), with capture@10 of 0 both ways.
   - Cause: S6 (AusLAMP mantle conductivity) is 0 at all 15 Tennant Creek positive cells and 1 at all 10 Cloncurry positive cells. S6 therefore works as a district label, and it carries Model A's largest coefficient (+3.13, standardised).
   - The baseline transfers best (capture@10 of 0.89 on Tennant Creek and 0.50 on Cloncurry).
3. **The buffer is decisive.** At 25 km, Model A's capture@10 falls to 0.36 and Model B's to 0.40. Two folds keep only 3–4 training positives, so this mostly shows training starvation in clustered data, not just overfitting.
4. **Random CV is optimistic** (contrast only): Model A's capture@10 is 0.92 under random CV versus 0.80 under spatial CV.
5. **Sea cells rank high in the ML maps.** Gulf diagnostic points score at percentiles 61–86 for Model A and 74–84 for Model B (54–75 for the baseline), because AusLAMP S6 and P4 saturate over the sea. This is the documented sea-cell limitation.
6. **Every positive has source = 1**, versus 35 % of all cells. Model B's source weight (26.9) reflects this near-separation.
7. **Failure analysis:** 9 of 25 positive cells rank below percentile 80 under Model A or the baseline.
   - Explorer 142, Chariot/Malbec West and TC8: Model A only (percentiles 3–7; baseline 88–93).
   - Rover 1: low under both (Model A 11.8, baseline 78.7).
   - The Cloncurry cells (Kalman, Roseby, Eloise, SWAN/Mount Elliott, Starra) fail under the baseline: no deposition evidence is mapped there, so that component sits at the ε floor.
   - Starra is also an edge cell (68 % inside the data footprint).

## Stretch (AI/ML priority 1)
- **Per-cell uncertainty** (Model A, 55 refits: 5 fold models + 50 positive-block bootstrap refits): 81 % of cells with a mean percentile ≥ 90 stay in the top 10 % in at least 80 % of refits.
  - The percentile spread is *largest near the known districts* (std 12 percentile points within 25 km versus 8 beyond 250 km).
  - So it measures refit instability, not extrapolation risk. The Phase 4 coverage flag must cover extrapolation separately.
- **Ablations** (reported only, never used to change the design):
  - Dropping deposition features leaves Model A unchanged (capture@10 difference exactly 0).
  - Dropping source costs Model A 0.16 capture@10 [−0.31, 0.00].
  - In the baseline, removing deposition costs 0.16 capture@10 [−0.48, +0.06], and removing source costs 0.065 AUC [−0.13, −0.03].
  - ε ∈ {0.001, 0.01, 0.05} changes capture@10 by at most 0.04.

## Implication for Phase 4 (to decide)
The served score should stay the **label-free baseline**, with Model A and Model B shown alongside as data-driven comparisons. The ML models are not significantly better, Model A fails the district-transfer test, and the ML maps rank sea cells higher. This is a recommendation; the decision is open.
