# GeoMine: IOCG prospectivity, Tennant Creek – Mount Isa (AI/ML track)

**Summary.** I built a 2 km prospectivity ranking (191,718 cells, EPSG:3577) from GA's IOCG mineral-potential inputs (Murr et al. 2019), labelled by 28 strict IOCG deposits (Huston et al. 2024 update). A **label-free mineral-system baseline** is the served score. Two PU logistic models and a GBDT were validated against it, and against both of GA's maps, under 50 km spatial block CV. **No data-driven model beats the baseline significantly, and the 30-layer model fails cross-district transfer.** That negative result is the main finding. A grounded analyst answers questions over the same API. Scores are **relative rankings, not probabilities**. Every number here comes from an executed script; details are in `reports/*.md` and `eval/`.

## 1. Mineral-system framing and data

The four mineral-system components follow GA's criteria codes:
- **source** (S1–S6): metal, fluid and ligand sources;
- **energy** (D1–D3): heat sources that drive fluid flow;
- **pathway** (P1–P4): faults and crustal boundaries;
- **deposition** (T1–T3): Fe-oxide chemical traps, redox gradients and alteration.

**Layer audit** (`reports/layer_audit.md`, `configs/features.yaml`). 86 inventoried layers, each classified exactly once:

| Class | Layers | What they are |
|---|---|---|
| feature | 31 | GA input/proxy rasters: Solid Geology, Major Crustal Boundaries, AusLAMP, AusREM, magnetite/hematite inversions |
| baseline-only | 10 | GA potential maps (final + 4 components) for the comprehensive and consistently-mapped assessments |
| excluded | 45 | duplicate GeoTIFF exports, a constant template raster, a data-acquisition boundary |

- No package layer is derived from deposit or occurrence locations.
- `T1a` is pixel-identical to `S4`. It is kept in both baseline components, following GA's rationale, but given to the ML models only once.
- Every input raster is integer 0–1000 with no NoData value. `D3`/`P3` zero blocks are treated as missing (about 700 cells each).
- Inputs were resampled with GDAL `average`, so a binary layer becomes the fraction of the cell covered.

**Grid.** The grid extent is GA's raster footprint (434 × 479 cells). It is smaller than the brief's bounding box, so there are 191,718 valid cells rather than ~330,000. Sea cells are kept and flagged: no data-derived coastline exists in the package.

**Labels** (`reports/label_counts.md`). The strict rule is Appendix C group *Iron oxide copper-gold* (DG 801), committed in `configs/deposit_classes.yaml`.

| Step | All deposits | Strict IOCG |
|---|---|---|
| Appendix A rows | 1,094 | 43 |
| with coordinates | 1,069 | 43 |
| inside the brief's bounding box | 178 | 29 |
| inside GA raster footprint | 113 | 28 (Osborne dropped) |
| unique positive 2 km cells | – | **25** |

- The 25 positive cells fall in two clusters: **Tennant Creek (15)** and **Cloncurry–Mount Isa (10)**.
- A 4-deposit sensitivity set (IOCG only in a secondary class column) is never used for headline metrics.

## 2. Methods and leakage controls

**Baseline** (label-free, a priori; `configs/features.yaml`):
1. Each criterion takes the max over its sub-classes.
2. Each component is the fuzzy OR of its criteria, clipped to [ε = 0.01, 1].
3. S = 100 · ∏ cᵢ^(1/4), an equal-weight geometric mean of the 4 components.

The decomposition is exact: score = 100 − Σ component deductions = floor + Σ layer points. The maximum error over all cells is 4×10⁻¹⁴, and this is tested.

**Data-driven models** (positive–unlabelled, PU):
- **Model A:** L2 logistic regression on the 30 layers.
- **Model B:** L2 logistic regression on the 4 log-components.
- **Background:** all unlabelled training cells more than 10 km from a training positive. Unlabelled cells are never treated as negatives.
- **C:** chosen by inner spatial CV, inside each fold.
- **GBDT:** depth 2 with monotone constraints. Kept only if its paired capture@10 gain over Model A had a CI above 0.

**Leakage controls**, each backed by a test:
- GA potential maps are used only for comparison.
- No feature is derived from deposits; deposits are used only for labels, evaluation and post-hoc `min_km_from_known`.
- Scaling, imputation and C are fitted inside training folds.
- The baseline has no label input; adding label or GA columns cannot change it.

**Validation:**
- 50 km blocks, 5 folds × 5 positive cells, 12 positive blocks, and a 10 km train/test buffer.
- All methods use the same folds and are scored by within-fold percentile.
- 95 % CIs come from 2,000 block-bootstrap resamples, with paired differences on the same resamples.
- Unlabelled cells contain undiscovered deposits, so AUC is biased. **Capture @ % area is the primary metric.**

## 3. Results: spatial CV (25 positive cells tested)

| Method | Capture@5 | **Capture@10** [95 % CI] | Capture@20 | AUC [95 % CI] |
|---|---|---|---|---|
| Baseline (label-free, served) | 0.60 | **0.72** [0.41, 0.91] | 0.76 | 0.904 [0.80, 0.96] |
| Model A (30 layers) | 0.72 | **0.80** [0.52, 1.00] | 0.80 | 0.826 [0.58, 0.98] |
| Model B (4 components) | 0.64 | **0.76** [0.50, 0.91] | 0.84 | 0.933 [0.86, 0.97] |
| GBDT (not kept) | 0.68 | 0.76 [0.44, 0.96] | 0.88 | 0.920 [0.80, 0.98] |
| PU bagging, 20 LR, C=1 (experimental) | 0.68 | 0.80 [0.52, 1.00] | 0.80 | 0.870 [0.69, 0.98] |
| GA comprehensive\* | 0.48 | 0.60 [0.20, 0.87] | 0.77 | 0.881 [0.77, 0.94] |
| GA consistently-mapped\* | 0.36 | 0.36 [0.10, 0.74] | 0.48 | 0.788 [0.68, 0.90] |

\*GA's maps were built **knowing the deposit locations**, so they are an optimistic reference, not a like-for-like competitor. On these 25 cells they score below the baseline, but the differences are not significant: baseline − GA comprehensive capture@10 = +0.12 [−0.17, +0.46].

![Success-rate curves](reports/figures/success_rate_curves.png)

**Honest negative results:**
1. **No model is significantly better than the baseline at capture@10.**
   - Model A − baseline: +0.08 [−0.15, +0.35].
   - Model B − baseline: +0.04 [0.00, +0.14].
   - Only Model B's AUC gain is significant: +0.029 [0.011, 0.061].
   - The GBDT was dropped: −0.04 [−0.16, 0.00] versus Model A.
2. **Model A fails cross-district transfer.** Trained on one district and tested on the other, its AUC is 0.37 on Tennant Creek and 0.24 on Cloncurry, with capture@10 of 0 both ways.
   - S6 (AusLAMP mantle conductivity) is 0 at all 15 Tennant Creek positives and 1 at all 10 Cloncurry positives. It acts as a *district label*, and carries Model A's largest coefficient (+3.13).
   - The baseline transfers best: capture@10 of 0.89 on Tennant Creek and 0.50 on Cloncurry.
3. **The buffer is decisive.** At 25 km, capture@10 drops to 0.36 for Model A and 0.40 for Model B: two folds keep only 3–4 training positives.
4. **Random CV is optimistic** (shown as a contrast only): Model A's capture@10 is 0.92 under random CV versus 0.80 under spatial CV.
5. **PU bagging does not replace the baseline** (upgrade; rule written before the run, `docs/model_selection_protocol.md`). Mean-fold AUC 0.870 vs 0.903, delta −0.034 [−0.19, +0.12], worst fold 0.638 vs 0.798. Model B passes every metric check (+0.029 [+0.015, +0.071]) but has no exact layer-level attribution, a validity condition fixed beforehand, so the served score is unchanged. Details: `docs/ml_upgrade.md`.
6. **Small-N variance.** Per-fold capture@10 ranges from 0.24 to 1.00 for the baseline. With 25 cells, one cell is 0.04 of capture.

**Decision:** the API serves the **label-free baseline**. Models A and B are shown alongside as comparisons, with exact linear attributions.

**Stretch work** (`scripts/stretch_uncertainty_ablation.py`; run with `python scripts/run_all.py --with-optional`):
- **Uncertainty.** Model A was refitted 55 times. 81 % of cells with a mean percentile ≥ 90 stay in the top 10 % in at least 80 % of refits. The spread is largest *near* known districts (std 12.1 percentile points within 25 km, 7.9 beyond 250 km). So it measures refit instability, not extrapolation risk, and the coverage flags cover extrapolation separately.
- **Ablations** (reported, never used to choose the design):
  - Removing deposition costs the baseline 0.16 capture@10 [−0.48, +0.06] and leaves Model A unchanged.
  - Removing source costs Model A 0.16.
  - ε ∈ {0.001, 0.01, 0.05} moves capture@10 by at most 0.04.

## 4. Targets and failure analysis

**Top 10 targets ≥ 10 km from any of the 113 in-grid Appendix A deposits** (`/targets`, 20 km separation, offshore excluded). Distance from known deposits is a post-hoc filter, not a feature.

| # | Cell | Lat, lon | Score | Reason (top drivers) |
|---|---|---|---|---|
| 1 | c_297_77 | −19.558, 134.248 | 100 | P2a (pathway), T1a (deposition), D1a (energy) |
| 2 | c_302_86 | −19.645, 134.422 | 100 | T1a (deposition), D1b (energy), D2c (energy) |
| 3 | c_294_93 | −19.498, 134.553 | 100 | T1a (deposition), D1b (energy), D2a (energy) |
| 4 | c_316_111 | −19.887, 134.906 | 100 | S4 (source), T1a (deposition), D1c (energy) |
| 5 | c_298_59 | −19.581, 133.904 | 100 | T1a (deposition), D1b (energy), D2c (energy) |
| 6 | c_325_126 | −20.043, 135.198 | 100 | P2a (pathway), T1b3 (deposition), D1a (energy) |
| 7 | c_317_65 | −19.921, 134.024 | 100 | P2a (pathway), T3 (deposition), D1a (energy) |
| 8 | c_213_424 | −17.774, 140.763 | 100 | D2c (energy), S6 (source), T1b1 (deposition) |
| 9 | c_327_108 | −20.086, 134.853 | 100 | P2a (pathway), T1b3 (deposition), D1b (energy) |
| 10 | c_276_422 | −18.911, 140.807 | 100 | D2c (energy), S6 (source), T1b1 (deposition) |

- All ten saturate at 100. They are ordered by the Model A percentile, then the refit spread.
- Eight are in the Tennant Creek belt, driven by the Fe-rich unit (T1a ≡ S4). This follows from counting that one layer in both source and deposition, and is shown rather than hidden.

**Failure analysis** (`reports/failure_analysis.md`). 9 of 25 positive cells rank below percentile 80 out-of-fold under Model A or the baseline:
- **Explorer 142, Chariot/Malbec West, TC8:** low only under Model A (percentiles 3–7; baseline 88–93). This is the S6 district signature.
- **Rover 1:** no mapped deposition evidence.
- **Cloncurry cells (Kalman, Roseby, Eloise, SWAN/Mount Elliott, Starra):** deposition sits at the ε floor because no Fe-oxide trap layer is mapped there under cover. Starra is also an edge cell (68 % inside the footprint).

The baseline's weakness is therefore *missing deposition mapping under cover*, which is a data limitation, not a tuning problem.

## 5. Explanations, reliability and the grounded analyst

**What `/explain` returns:**
- score, regional percentile, 4 component deductions, and the top 3 layer-level drivers tagged by component;
- Model A and B percentiles and attributions;
- read-only GA values;
- confidence from flags: missing, thin (≥ 75 % of points from coarse geophysics), edge, far, unstable, disagree, offshore.

Confidence counts: 30,105 cells high, 92,630 medium, 68,983 low. The rule was revised once, using label-free distributions only, because the first version marked 91 % of cells low.

**Analyst** (`POST /ask`). Pipeline: policy guard → provider → numeric grounding validator → deterministic fallback.
- **Policy guard:** questions on drilling, assays, tenure, prices, probability or rule overrides always get deterministic refusals.
- **Tools:** in-process wrappers over the API services; no network or database access.
- **Grounding:** every number in the answer must match a tool output, the question or a whitelisted constant, at the precision shown.
- **No tool call, no acceptance:** an LLM answer without a successful tool call is ungrounded.

Results on 10 primary (CLAUDE.md Q1–Q10) and 8 secondary questions (`eval/README.md`):

| Provider | Q1–Q10 | R1–R8 | LLM's own answer accepted |
|---|---|---|---|
| deterministic (default) | 10/10 | 8/8 | n/a |
| ollama `qwen2.5:1.5b`, run 2 | 10/10 | 8/8 | 4/15 tool-routed questions; 11 fell back |
| ollama run 1 (archived; before the no-tool-call rule) | 7/10 | 5/8 | 10 accepted, only 4 met their criteria |
| groq `openai/gpt-oss-20b`, final (opt-in, free tier) | 10/10 | 6/8 | 24/28 tool-routed (incl. 10 unseen + 4 multi-turn); 511/511 numbers supported |

- Run 1 showed that number-only grounding accepts tool-less answers, including an invented layer name. The rule was added and tested before run 2.
- The small local model rarely produces a usable tool-grounded answer. The *guardrail*, not the LLM, keeps final answers correct.
- Q8's thin cell comes from the data: `c_319_304`, score 76.0, p96.9, low confidence, thin S6/D3/P4.

## 6. Limitations and next steps

**Limitations:**
- **Small N:** 25 cells in 2 clusters, so CIs are wide and transfer is untested beyond two districts.
- **Biased AUC:** undiscovered deposits sit in the background.
- **Saturated top end:** the baseline's top 5 % of cells is coarse (p95 = 65, p99 = 98), with many cells at 100 and sea cells ranking mid-table.
- **Deposition floor:** deposition is at the floor in 87 % of cells.
- **Hand-made offshore mask:** the offshore polygon is drawn by hand.
- **Criteria choice:** GA chose the criteria using published deposit geology, which is knowledge, not location leakage.
- **Local LLM is weak:** `qwen2.5:1.5b` is too small for reliable tool use.

**Another week:**
- Continuous deposition evidence (magnetic/gravity gradients) to lift the ε floor under cover.
- District-invariant features (drop or condition on S6) with leave-one-district-out as a selection criterion.
- Calibration diagnostics and counterfactuals ("what would change this score").
- A larger local model where memory allows.

**Data.** Contains data from Geoscience Australia, licensed under CC BY 4.0.
- Murr et al. (2019), IOCG mineral potential assessment, Tennant Creek – Mount Isa. Geoscience Australia, catalogue record 130587.
- Huston et al. (2021; 2024 update), Major Australian mineral deposits. Geoscience Australia, catalogue record 149917.
