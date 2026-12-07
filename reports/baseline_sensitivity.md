# Baseline sensitivity (EXPLORATORY - cannot change the served score)

Same 5 outer spatial folds, 25 positive cells, 191,718 cells and metric code as reports/validation.md. Some of these formulations were already seen in the notebook, so the results are exploratory by construction (docs/model_selection_protocol.md §5). Delta CIs: paired block bootstrap of mean-fold AUC.

| variant | mean_fold_auc | delta_vs_served | delta_ci95 | fold_aucs | worst_fold_auc | auc | n_pos | capture@5 | capture@10 | capture@20 | pct_zero_score | pct_at_max_tie | scored_cells | runtime_s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| served (geometric, eps-clipped) | 0.903 | 0.0 | [+0.000, +0.000] | 0.997, 0.994, 0.858, 0.798, 0.869 | 0.798 | 0.904 | 25 | 0.6 | 0.72 | 0.76 | 0.0 | 0.82 | 191718 | 0.171 |
| arithmetic mean | 0.91 | 0.006 | [-0.016, +0.025] | 0.997, 0.994, 0.843, 0.821, 0.893 | 0.821 | 0.911 | 25 | 0.68 | 0.72 | 0.8 | 0.0 | 0.82 | 191718 | 0.001 |
| soft geometric (eps=0.01) | 0.903 | -0.0 | [-0.000, +0.001] | 0.997, 0.994, 0.858, 0.798, 0.869 | 0.798 | 0.904 | 25 | 0.6 | 0.72 | 0.76 | 0.0 | 0.82 | 191718 | 0.002 |
| notebook geometric (layer mean, no floor) | 0.834 | -0.069 | [-0.161, -0.033] | 0.997, 0.998, 0.761, 0.556, 0.859 | 0.556 | 0.839 | 25 | 0.68 | 0.72 | 0.72 | 88.5 | 0.0 | 190318 | 0.021 |
| S4/T1a variant A (both, full credit) = served | 0.903 | 0.0 | [+0.000, +0.000] | 0.997, 0.994, 0.858, 0.798, 0.869 | 0.798 | 0.904 | 25 | 0.6 | 0.72 | 0.76 | 0.0 | 0.82 | 191718 | 0.096 |
| S4/T1a variant B (T1a removed) | 0.874 | -0.029 | [-0.047, -0.003] | 0.928, 0.982, 0.858, 0.798, 0.803 | 0.798 | 0.875 | 25 | 0.48 | 0.492 | 0.76 | 0.0 | 0.67 | 191718 | 0.087 |
| S4/T1a variant C (both, half credit) | 0.897 | -0.006 | [-0.009, -0.002] | 0.991, 0.981, 0.858, 0.798, 0.856 | 0.798 | 0.898 | 25 | 0.621 | 0.72 | 0.76 | 0.0 | 0.67 | 191718 | 0.139 |

## S4 / T1a duplicate evidence

* Numerical check on the 2 km grid: S4 and T1a are IDENTICAL in every cell (full-resolution pixel identity: reports/layer_audit.md).
* Lineage: both come from the same Solid Geology polygons (Stewart 2019; ASUD) in GA's criteria table - S4 'hematite/ironstone/BIF/magnetic sediments' as an Fe source, T1a 'pre- or syn-IOCG iron oxide-rich rocks' as a chemical trap. One mapped observation, two geological interpretations.
* Data-driven models: T1a is dropped (exact duplicate, `duplicate_of: S4_norm_int`); S4 is retained.
* Variant A counts the observation in two components (source via S4, deposition via criterion T1 = max(T1a, T1b*, T1c*)). Variant B keeps only the source interpretation. Variant C keeps both at half credit: S4' = T1a' = 0.5 x value before aggregation, so a fully covered cell contributes 0.5 (not 1) to each component's fuzzy OR. Component weights are unchanged and normalised: w_i / sum(w) = 1/4, so ln(S/100) = sum_i (1/4) ln c_i; halving reduces the shared layer's pull on both c_source and c_deposition.
* Geological consequence: in B, Fe-rich rocks no longer act as a trap, so cells whose deposition evidence is only T1a fall to the epsilon floor; C is between A and B.
* Decision: the served baseline (Variant A) is retained - exploratory analyses cannot change it.

![baseline sensitivity](figures/baseline_sensitivity_curves.png)
