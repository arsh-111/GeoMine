# GeoMine — Technical Interview Preparation

Branch `upgrade/mlpipeline`, commit `3eb9f2f`. Every answer is backed by code or artefacts. "SoT §N" refers to
`docs/GEOMINE_SOURCE_OF_TRUTH.md`. All numbers are actual values from the artefacts at this commit.

Review format (CLAUDE.md §15): 10 min demo, 25 min deep dive, 25 min live extension, 15 min Q&A.

---

## Part A — 60 questions and answers

### A1. Project and scope

**1. What is GeoMine in one sentence?**
A reproducible, explainable ranking of IOCG prospectivity on a 2 km grid over Tennant Creek – Mount Isa. It is
built from two GA downloads, served by an API and a map, and comes with a grounded analyst.

**2. Which track did you choose, and what did that change?**
The AI/ML track. The depth went into PU handling, spatial CV, bootstrap CIs, ablations, uncertainty, exact
attributions, a selection protocol and analyst grounding. The UI stays simple. The choice is stated at the top of
`README.md`.

**3. What does a score of 44.4 mean?**
The cell's mapped evidence ranks at the 91.3rd regional percentile. In the baseline, energy costs 18.7 points
and deposition 37.0 points below 100. It is **not** a 44 % chance of anything (SoT §8.5).

**4. Why is the score not a probability?**
- The baseline is a geometric mean of evidence values, not a likelihood.
- The ML models are trained on a PU sample with balanced weights and a near-positive exclusion zone, so their
  prior is wrong. No calibration was done.
- The served value is a percentile rank.

Code enforces the wording too: the grounding validator flags "probability" and "likelihood" unless the sentence
negates them (`grounding.py:wording`).

**5. What are the two input datasets?**
- GA's IOCG mineral potential File Geodatabase (`130587_00_1.zip`, Murr et al. 2019).
- Appendix A of the 2024 Major Australian Mineral Deposits compilation (`149917_01_1.xlsx`).

Both are SHA-256-pinned in `configs/data_sources.yaml`.

**6. Why 191,718 cells and not ~330,000?**
The brief's bbox gives about 330k cells. The grid is limited to GA's raster footprint, because outside it every
layer is empty. That leaves 434 × 479 = 207,886 rectangle cells, of which 191,718 have their centre inside the
footprint (`grid.py:is_valid`). This is a documented decision (README and REPORT) and a noted contradiction with
CLAUDE.md.

### A2. Geospatial

**7. Why EPSG:3577?**
It is equal-area and in metres. Cells, buffers, blocks and distances need metres, and degrees are not square
(about 104.6 × 110.7 km per degree at 20° S). A test checks that cells are 4 km² on the ground.

**8. How does a lon/lat become a cell?**
`GridSpec.lonlat_to_cell`:
1. transform EPSG:4283 → 3577;
2. col = ⌊(x − 80,000)/2,000⌋ and row = ⌊(−1,502,000 − y)/2,000⌋;
3. check the cell is valid (its centre is in the footprint), else `None`.

For Cloncurry this gives `c_374_399`.

**9. How are 90 m rasters aggregated to 2 km?**
`gdal.Warp` with `resampleAlg="average"` onto the exact grid geotransform, then ÷ 1000. A binary layer becomes
the fraction of the cell covered (`build_features.py:31 warp_to_grid`).

**10. Why "average" and not "nearest" or "mode"?**
- The layers are GA-normalised evidence values.
- Averaging keeps partial coverage: 11.5 % of a cell mapped as magnetite-rich gives 0.115.
- Nearest would make a 2 km cell depend on one 90 m pixel.

The overlays for display use nearest, so cells stay visibly blocky.

**11. How is NoData handled?**
The GA rasters have no NoData set; zero means "absent". For D3 and P3 only, zero is treated as missing
(`zero_is_missing`, `srcNodata=0`). Cells where all pixels are 0 become NaN: 696 for D3 and 704 for P3. They are
listed in `missing_layers` and raise the `missing` flag.

**12. What is the S4/T1a issue?**
The two layers are pixel-identical (max diff 0.0); they are the same Fe-rich rock polygons. The baseline keeps
both, following GA's rationale (source and trap). The ML models drop T1a to avoid perfect collinearity. A
sensitivity run shows that removing T1a lowers baseline mean-fold AUC from 0.903 to 0.874.

**13. How do you handle the sea?**
No layer gives a reliable coastline, so cells are not masked. An approximate polygon in `places.yaml` flags 40,589
cells as offshore. Those cells are always low confidence and excluded from targets by default.

### A3. Labels

**14. How did you get 25 positives?**
- 43 strict IOCG rows nationally.
- 29 inside the bbox, then 28 inside the footprint (Osborne drops out).
- 28 snapped deposits; three cells hold two deposits each, giving 25 unique cells (`reports/label_counts.md`).

**15. Why strict principal group only?**
Rule 9: don't broaden classes to improve metrics. The secondary-IOCG deposits (Lady Ella, Nobles Nob, Northern
Star, Mount Colin) form a separate sensitivity set. Iron oxide apatite is excluded because it is Cu-Au poor.

**16. Why commit the class decisions in YAML instead of reading Appendix C?**
So the labels reproduce from the two primary files alone (CLAUDE.md §6). Appendix C is downloaded only for
provenance. A test asserts that the labels read only Appendix A.

**17. Why are unlabelled cells not negatives?**
Appendix A lists known major deposits. A blank cell may be undiscovered, minor or unexplored. Treating blanks as
negatives teaches "unexplored = barren" and turns AUC into a fake accuracy.

**18. What are the 113 "known deposits" used for?**
Only the post-hoc `min_km_from_known` target filter, distance context and the map overlay. Never features or
labels (rule 2).

### A4. Baseline

**19. Write the baseline formula.**
- Criterion s_k = max over its sub-layers.
- Component c = clip(1 − ∏(1 − s_k), 0.01, 1).
- S = 100·∏ c_i^{¼}.

`baseline.py:54`.

**20. Why a geometric mean across components?**
The mineral-systems model needs source **and** energy **and** pathway **and** trap. A weak component should pull
the score down, which a geometric mean does and an arithmetic mean does not.

**21. Why the ε floor?**
Without it, one empty component forces S = 0. The notebook variant without a floor gave 88.5 % zero scores. With
ε = 0.01, an empty component multiplies the score by about 0.316.

**22. Why fuzzy OR inside a component?**
Any sufficient process satisfies a component. Adding more evidence raises the value monotonically, and it never
exceeds 1.

**23. How do the explanations sum exactly?**
ln(S/100) = Σ ¼ ln c_i, so:
- deductions D_i = (100 − S)·logc_i/Σlogc sum to 100 − S;
- gains P_i = (S − 1)·G_i/ΣG, with G_i = ¼(ln c_i − ln ε), sum to S − 1.

Layer points split each component by e_k = −ln(1 − s_k). Maximum error over all cells: 4.3e-14.

**24. Is the baseline label-free?**
Yes, by construction. `compute_baseline` takes no labels, the weights are equal and the breakpoints come from GA's
normalisation. `test_baseline_is_label_free_by_construction` checks this.

**25. Why are 1,570 cells tied at 100?**
All four components are saturated (each has a criterion at 1.0). The metrics use tie-aware expected values, and
targets break ties by Model A percentile, then refit stability, then cell id.

### A5. Machine learning

**26. Describe Model A.**
Median imputer with missing indicators → standard scaler → L2 logistic regression with balanced class weights, on
30 layers. C is picked from a 7-value grid by inner 3-fold spatial CV inside each training fold (final C = 0.003).

**27. Describe Model B.**
A logistic regression on the log of the 4 baseline components: a learned-weight baseline. Standardised
coefficients: source 26.9, deposition 0.74, energy 0.44, pathway 0.31.

**28. Why was the GBDT rejected?**
The pre-set rule needed the paired Δcapture@10 against Model A to have a CI lower bound > 0. It got −0.040
[−0.160, 0]. It also has no exact layer attribution.

**29. Explain your PU bagging.**
- 20 members.
- Each is fitted on all training positives plus 20 × n_pos background cells, drawn without replacement from the
  > 10 km PU background, with seed 20261204.
- The score is the mean of the members' log-odds; disagreement is their std.
- Attribution is exact integrated gradients from the median cell (`pu_logistic.py:70`).

**30. Why average log-odds and not probabilities?**
The members are linear in z, so averaging log-odds keeps the ensemble affine. That makes integrated gradients
exact and additive. Probabilities would also look calibrated when they are not.

**31. Is PU disagreement an uncertainty estimate?**
Only a descriptive spread caused by background resampling. It is not calibrated uncertainty, and the API and docs
label it so.

**32. How is class imbalance handled?**
`class_weight="balanced"` in every model. The ranking metrics (AUC, capture) do not depend on a threshold.

**33. What did Model A learn, and why is that a problem?**
Its largest coefficient is S6, the mantle conductor, at +3.13. S6 is a district-scale signal. In
leave-one-district-out, Model A gets AUC 0.367 and 0.243: it learns where the known districts are, not a
transferable rule.

### A6. Validation

**34. Describe your spatial CV.**
- 50 km blocks (25 × 25 cells).
- 5 folds; positive blocks are balanced first, so each fold has 5 positives.
- A 10 km buffer removes training cells near any test cell.
- Everything fitted on labels stays inside the training fold.
- Split checks raise on any shared cell or block, or a gap under 10 km (the actual minimum is 10.198 km).

**35. Why do you need a buffer if the blocks are disjoint?**
A cell on a block edge has neighbours in the adjacent block, a few km away. Without a buffer, near-duplicates of
test positives would sit in training.

**36. How large is the random-CV optimism?**
Model A AUC is 0.969 under random CV against 0.826 under spatial CV. With a 25 km buffer it falls to 0.576.

**37. Define capture@10.**
The expected share of positive cells inside the top 10 % of area, with ties broken at random. It is the primary
metric because it answers "if I explore 10 % of the area, how many known deposits do I cover?"

**38. Why is AUC biased here?**
It ranks positives against unlabelled cells, and the unlabelled set contains undiscovered deposits. A good map
that ranks those highly is penalised for it.

**39. How are CIs computed?**
- Block bootstrap: 2,000 resamples of the 12 positive blocks.
- Paired across methods (the same resamples), 95 % percentile intervals.
- The unlabelled background is not resampled (a known limitation).

**40. Headline results?**
Pooled out-of-fold:

| Method | AUC | Capture@10 |
|---|---|---|
| Baseline | 0.904 | 0.72 |
| Model A | 0.826 | 0.80 |
| Model B | 0.933 | 0.76 |
| PU bagging | 0.870 | 0.80 |
| GA comprehensive | 0.881 | 0.60 |
| GA coverage | 0.788 | 0.36 |

No ML model beats the baseline with a CI that excludes 0, except Model B on AUC: +0.029 [0.011, 0.061].

**41. Is the GA comparison fair?**
No, and it is stated as such. GA built its maps knowing the deposit locations, so it is an optimistic reference.
GA's maps are never used as features or labels.

**42. How many deposits were tested?**
25 positive cells, from 28 deposits, all evaluated out of fold.

### A7. Model selection

**43. What is the selection rule?**
`configs/cv.yaml: selection`. A candidate replaces the baseline only if all of these hold:
- Δ mean-fold AUC ≥ 0.02, with a paired CI lower bound > 0;
- capture@10 drops by at most 0.04;
- worst fold drops by at most 0.05;
- training ≤ 600 s and ≤ 8 GB;
- exact layer-level attribution.

Ties within 0.02 go to the simpler model.

**44. Why not serve Model B?**
It passes the AUC tests (Δ +0.029, CI [+0.015, +0.071]). It fails the layer-level attribution requirement: it
only sees 4 components, so it cannot answer Q5. It is also almost source-only, and its east-district capture@10
is 0.

**45. Was the protocol pre-registered?**
No. It was written before the upgrade experiments but after the Phase 3 results had been seen. The protocol
document says so.

**46. What stops someone from serving a different model silently?**
`build_explanations.py` exits 1 if the protocol selects anything other than the baseline. Switching is declared
an architectural change.

### A8. Explanations and targets

**47. How do you explain an ML cell?**
- Models A and B: exact β·z contributions, summed per component, plus the intercept, equal the log-odds.
- PU bagging: exact integrated gradients plus F(reference).

The contributions explain log-odds, not percentile points, which are a monotone transform.

**48. What makes a cell "low confidence"?**
- One level is lost per data flag (missing, thin, edge).
- One more is lost if any model flag is set (unstable refits with std > 15, or |baseline − A percentile| > 30).
- 0 lost → high, 1 → medium, ≥ 2 → low. Offshore → low.

Counts: 30,105 / 92,630 / 68,983.

**49. What is "thin"?**
At least 75 % of the cell's layer points come from coarse geophysics (S6, D3, P3, P4). It applies to 102,234
cells.

**50. How are targets chosen?**
1. Precomputed order: score, then Model A percentile, then refit std, then cell id.
2. Filters: distance to a known deposit, onshore, optional bbox.
3. Greedy ≥ 20 km separation in EPSG:3577.

Reasons come from the top drivers. With min 10 km, target 1 is `c_297_77` (10.6 km from a deposit).

**51. Why does the API default return known deposits as targets?**
`min_km_from_known` defaults to 0: it is a post-hoc filter, not a feature. The UI asks for 10 km.

### A9. Backend, frontend, deployment

**52. Why precompute everything?**
- Speed: millisecond lookups.
- Reproducibility: the served numbers are the validated numbers.
- No silent training in `docker compose up`.

The API fails fast without artefacts (`GEOMINE_STRICT_STARTUP`).

**53. Where is the business logic?**
In `src/api/services.py`, which has no FastAPI imports. It is shared by the routes, the analyst `Toolbox` and
MCP. A test checks that the analyst tools return the same facts as the REST API.

**54. How does the frontend stay in sync with the API?**
The OpenAPI schema is exported to `frontend/openapi.json`, and `openapi-typescript` generates `schema.d.ts`. A
snapshot test fails if the API contract drifts.

**55. Why PNG overlays instead of tiles?**
- 2 km cells over about 870 km give 1044 × 961 px images.
- Nearest-neighbour resampling keeps the cells crisp.
- Tiles were unnecessary (Phase 5 check).

The PNGs are rendered in EPSG:3857, because MapLibre stretches images linearly in Mercator.

**56. What did parallelising the CV change?**
- `train_evaluate` went from 690–1,149 s to 436–499 s.
- Out-of-fold scores differ by ≤ 2.6e-7 (BLAS thread count changes the summation order).
- Every metric and output is byte-identical.

A threaded GDAL audit crashed and was reverted.

### A10. Analyst and MCP

**57. How does the analyst avoid hallucinated numbers?**
- Every number in the answer must match a tool output (rounding tolerance), a whitelisted constant or a number in
  the user's question.
- If not, one rewrite with feedback, then the deterministic fallback.
- If still ungrounded, the answer is withheld.

**58. Does "10/10" mean the LLM is good?**
No.
- Q6, Q7 and Q10 are answered by the deterministic guard.
- Of the 7 tool-routed questions, Groq's own answer was accepted on 6; Q4 fell back.
- With the guard bypassed, Groq failed Q6, Q7 and Q10.

10/10 measures the system.

**59. What can the validator not catch?**
Semantic mislabels outside score, percentile and AUC. In Q4, Groq called a "share in the top 10 %" a "capture
rate", and that passed.

**60. Does the analyst use MCP?**
No. `/ask` calls `Toolbox` → `services` in-process. The MCP server is an optional, separate process that wraps
the same Toolbox and Analyst for external clients (stdio, or HTTP on :8001/mcp).

---

## Part B — 10 live-coding tasks

Each task lists the file to edit, the expected change, the test to add and the pitfalls. They are realistic
extensions that fit the existing design.

**1. Add a new feature layer.**
- Change: add an entry to `configs/features.yaml` (layer, component, kind, missing rule, thin tag).
- Run: `features` → `baseline` → `train_evaluate` → `explanations` → `layers`.
- Test: `validate_feature_table` passes; the feature count assertion in `test_features.py` is updated.
- Pitfalls: it must not be derived from deposits (rule 2) or GA potential (rule 1); add a `layer_audit` decision;
  the ML column list changes, so Model A's version hash changes.

**2. Change the baseline component weights.**
- Change: `features.yaml: baseline.weights` (for example deposition 2).
- Code: none — `compute_baseline` normalises w/Σw.
- Test: `test_exact_log_decomposition_and_shares` still holds; add a hand-computed score test for the new weights.
- Pitfall: the weights must be justified a priori (rule 5), not tuned on the deposits.

**3. Add `max_confidence_level` to `/targets`.**
- Change: a `Query` parameter in `main.py:137`; a mask in `services.targets`; the schema field; regenerate
  `openapi.json`.
- Test: `test_api.py`, checking that all returned targets have confidence ≥ the requested level, plus a 422 for
  bad values.
- Pitfall: the OpenAPI snapshot test fails until `scripts/export_openapi.py` is rerun.

**4. Add a capture@15 metric.**
- Change: `evaluate.metric_row` already takes area shares; add 0.15 to the configured list in `cv.yaml`.
- Test: a toy-case test in `test_metrics.py` with a known answer.
- Pitfall: the report tables and CSV columns change; the selection rule is unaffected.

**5. Add a named place to the analyst.**
- Change: `configs/places.yaml` (lat, lon) and aliases in `analyst.yaml`.
- Test: `test_places_config.py`; a router test checking that "near <place>" resolves.
- Pitfall: place coordinates count as grounding sources, so check the numbers in answers.

**6. Make the target model selectable in the UI.**
- Change: add a `model` parameter to `getTargets` in `client.ts`; a select in `TargetList`; pass it through
  `App.loadTargets`.
- Test: a Vitest test that the client sends `model=model_PUBAG`.
- Pitfall: label it "experimental" and keep the baseline as the default.

**7. Add a new analyst tool, `get_layer_value(lat, lon, layer)`.**
- Change: a `Tool` in `Toolbox._build` with a JSON schema, backed by `services.explain().layer_values`.
- Test: `test_analyst_agent.py`: the tool result equals `/explain`; invalid layer → `ToolError`.
- Pitfall: the deterministic router needs an intent to use it; MCP exposure is optional.

**8. Add a "missing layer" filter to `find_uncertain_high_scores`.**
- Change: in `tools.py`, add an optional argument that requires `missing_layers` to be non-empty.
- Test: the returned cells all have missing layers.

**9. Use a 75 km block size as a sensitivity run.**
- Change: `cv.yaml: blocks.size_m` would change the headline, so instead add a separate sensitivity run in
  `train_evaluate.py` modelled on `oof25`.
- Test: `test_block_size_is_at_least_50km` still passes; `split_checks` holds.
- Pitfall: with 25 positives, larger blocks give unbalanced folds. Report how many positives each fold gets.

**10. Add a grounding check for "capture rate" mislabels.**
- Change: extend `GroundingValidator.mislabels` to treat "capture" as a label kind, matched against `capture@*`
  keys.
- Test: an answer calling `share_in_top10` a capture rate is flagged; a correct capture@10 passes.
- Pitfall: avoid false positives on "capture" used in other senses. Fixes the known Q4 gap.

---

## Part C — Likely follow-ups to prepare

- "What would you do with another week?" — calibration under PU assumptions, more deposit data (occurrences),
  semantic grounding, a hosted demo, load testing (SoT §24).
- "What would you do differently?" — pre-register the selection protocol before seeing any results; build a
  district-transfer metric into the protocol.
- "What is your biggest worry about the results?" — 25 positives in two districts; 85 % of the map (162,970 cells)
  is > 100 km from any known IOCG cell, so the validation says nothing there.
