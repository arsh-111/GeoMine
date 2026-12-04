# Phase 4 — Explanations & API: status (2026-12-05)

All numbers below come from executed scripts (`explanations_summary.md`, `data/outputs/manifest.json`) and the test suite.

## What the API serves
- **Primary score:** the label-free baseline (decision 2026-12-04).
- **Alongside it:** Model A and Model B regional percentiles, their exact attributions, the Model A refit spread, and read-only GA potential values (both GA assessments) under `reference.ga_potential`.

## Exact explanations
There are two exact identities for the baseline, plus one for each ML model.

| Identity | Max \|error\| over 191,718 cells |
|---|---|
| score = 100 − Σ component deductions | 2.8e-14 |
| score = floor (1.0) + Σ layer points | 4.3e-14 |
| Model A: Σ contributions + intercept = log-odds | 1.1e-14 |
| Model B: Σ contributions + intercept = log-odds | 1.4e-14 |

- **How the layer points are split:** the fuzzy OR is additive in log space, and each criterion's share goes to the sub-class layer that holds the max. Criteria that are saturated (= 1) share their component's points equally; this is a documented convention.
- **Drivers:** the top 3 items by |points|, mixing supporting layers (+) and limiting components (−), each tagged with its component.

## Reliability
- **Rule revised once, before any use.** The first version marked 96 % of cells thin and 91 % low, which carried no information. I revised it using only label-free distributions:
  - **thin:** at least 75 % of the cell's points above the floor come from the coarse geophysics layers (S6, D3, P3, P4);
  - **far:** more than 100 km from a known IOCG cell; shown as a flag and reason but costs no confidence level;
  - **model flags:** unstable or disagree together cost at most one level.
- **Result:** 30,105 cells high, 92,630 medium, 68,983 low.
- **Flag counts:**

  | Flag | Cells |
  |---|---|
  | missing | 1,400 |
  | thin | 102,234 |
  | edge | 717 |
  | far | 162,970 |
  | unstable | 30,635 |
  | disagree | 74,436 |
  | offshore | 40,589 |

- **Offshore** uses an approximate hand-drawn Gulf polygon, not project data. All Gulf diagnostic points fall inside it; the land points and all 113 known deposits fall outside.
- **Acceptance Q8 candidates exist:** onshore cells at p≥99 that are low confidence because D3 is missing (e.g. `c_265_430`, 140.94 E, 18.70 S).

## Targets (`/targets`)
- **Ranking:** baseline score, then ties broken by Model A percentile, then by refit spread, then by cell id.
- **Separation:** greedy, 20 km by default.
- **Distance from known deposits:** `min_km_from_known` measures distance to all 113 in-grid Appendix A deposits and is applied after scoring.
- **Offshore:** offshore cells are excluded by default.
- **Observation:** the top 5 targets at ≥10 km from known deposits all score 100, lie in the Tennant Creek district, and each cites T1a (Fe-rich units). This follows from the approved decision to keep S4/T1a in both components of the baseline, plus the Model A tie-break. Phase 5/6 should show it rather than hide it.

## Service
- **Docker:** the `api` stage plus `docker-compose.yml` mounts `data/` read-only. I verified that `docker compose up` gives a healthy container.
- **Missing artefacts:** strict startup exits with code 3 and says to run `scripts/run_all.py`. With strict startup off, data endpoints answer 503.
- **Overlays:** PNGs are warped from EPSG:3577 to EPSG:3857 with nearest-neighbour sampling at 1 km pixels. A test checks that the pixel at each sampled cell centre has that cell's colour for 99 % of 300 sampled cells.
