# Upgrade benchmarks: before (commit 4e9fbcb) vs after (branch upgrade/mlpipeline)

Machine: Windows 11 laptop, 16 GB RAM, Docker Desktop (Linux VM, 7.6 GB), no GPU. All runs in the project
Docker images. "Before" = pre-upgrade code and artefacts (`geomine-*:pre-upgrade` images, a copy of the
pre-upgrade `data/`); "after" = this branch. Timings are wall clock, single runs unless stated; peak memory =
peak RSS of the child process (`getrusage(RUSAGE_CHILDREN)`).

## 1. Ranking quality (same 25 positive cells, same 5 outer folds, 50 km blocks, 10 km buffer)

Out-of-fold. Mean-fold AUC is the protocol's primary metric (CI: paired block bootstrap over positive blocks).

| Method | Role after upgrade | Mean-fold AUC [95 % CI] | Worst fold | Pooled AUC | cap@5 | cap@10 | cap@20 | n pos |
|---|---|---|---:|---:|---:|---:|---:|---:|
| Baseline (before = after) | **served** | 0.903 [0.79, 0.94] | 0.798 | 0.904 | 0.60 | 0.72 | 0.76 | 25 |
| Model A (unchanged) | comparison | 0.826 [0.60, 0.98] | 0.601 | 0.826 | 0.72 | 0.80 | 0.80 | 25 |
| Model B (unchanged) | comparison | 0.932 [0.85, 0.96] | 0.862 | 0.933 | 0.64 | 0.76 | 0.84 | 25 |
| **PU bagging (new, C = 1)** | experimental | 0.870 [0.69, 0.97] | 0.638 | 0.870 | 0.68 | 0.80 | 0.80 | 25 |
| GA comprehensive (reference) | - | 0.881 [0.74, 0.93] | 0.695 | 0.881 | 0.48 | 0.60 | 0.77 | 25 |
| GA consistently mapped | - | 0.788 [0.69, 0.91] | 0.702 | 0.788 | 0.36 | 0.36 | 0.48 | 25 |

Baseline, Model A, Model B and GA rows reproduce the pre-upgrade numbers exactly. Selection rule outcome:
no candidate qualifies; **the served score is unchanged** (PU bagging: delta -0.034, CI [-0.185, +0.120];
fails min_improvement, CI and worst-fold guards. Model B: delta +0.029, CI [+0.015, +0.071], passes every metric
check but has no exact layer-level attribution, a validity condition fixed in the protocol beforehand).

Exploratory only (cannot select): nested-C PU bagging 0.891 (worst fold 0.616); C = 0.01 / 0.1 / 10:
0.900 / 0.887 / 0.865. Baseline aggregation variants: `reports/baseline_sensitivity.md`.

## 2. Runtime and memory (pipeline)

| Step | Before s | After s | Before peak MB | After peak MB | Why |
|---|---:|---:|---:|---:|---|
| features | 30.4 | 36.3 (clean run) | 430 | n/m | code unchanged |
| baseline | 2.1 | 2.3 (clean run) | 392 | n/m | code unchanged |
| train_evaluate | 591.2 | 876.9 (clean run: 669.4) | 961 | 953 | + PU bagging main CV (7.1 s), 25 km / random contrasts for PU, nested-C PU (inner spatial CV), 3 C-sensitivity runs, bootstrap of mean-fold AUC |
| failure_analysis | - | 13.8 | - | 560 | |
| stretch (uncertainty, ablations) | - | 408.2 | - | 942 | code unchanged |
| baseline_sensitivity (new) | - | 7.8 | - | 730 | |
| explanations | - | 26.6 | - | 1072 | + PU IG contributions (30 columns) |
| layers | - | 7.2 | - | 775 | + 2 PNG overlays |

PU bagging CV training: 7.1 s for 5 folds x 20 members (Model A, with inner C search: 334.6 s in this run).

## 3. Serving (API, in-process TestClient, 300 random cells, 30 target queries; two paired runs)

| Metric | Before run 1 / 2 | After run 1 / 2 |
|---|---|---|
| `/cell` p50 / p95 ms | 7.80 / 9.31 ; 7.34 / 10.95 | 6.51 / 15.37 ; 7.60 / 11.19 |
| `/explain` p50 / p95 ms | 7.74 / 9.87 ; 7.56 / 10.34 | 7.58 / 13.21 ; 6.59 / 7.98 |
| `/targets` p50 / p95 ms | 13.14 / 14.51 ; 12.66 / 15.53 | 13.62 / 15.79 ; 13.94 / 17.27 |
| `/targets?model=model_PUBAG` p50 / p95 ms | n/a | 17.50 / 20.65 ; 15.12 / 17.13 |
| startup s (load artefacts) | 8.05 ; 4.28 | 3.87 ; 5.33 |
| API process peak RSS MB | 617 ; 611 | 703 ; 692 |
| Compose: API healthy after | - | 11 s |

Latency: no measurable change (run-to-run noise is larger than the difference). Memory: +80 MB from the PU
columns in the cell table. Scores are precomputed, so the API never runs a model per request.

Model inference (all 191,718 cells, 30 features; same session):

| Model | Batch s | Single-cell ms | File size |
|---|---:|---:|---:|
| Model A | 0.135-0.151 | 1.1-1.7 | 3.0 kB |
| PU bagging (20 members) | 2.7-3.8 | 13.5-18.9 | 124.9 kB |

Artefacts: `data/outputs` 46 MB -> 58 MB; `model_card.json` 12 kB.

## 4. Uncached full run (fresh clone, fresh image, downloads included)

Fresh clone of `be5f796`, fresh image, all 15 steps from GA downloads: **passed**, 2,881 s (48 min 01 s), peak
2,095 MB (GDAL inventory step). Every artefact is byte-identical to the development build except timing/memory
fields (`reports/upgrade_reproducibility.md`). For reference, the pre-upgrade clean run (Phase 7, 14 steps) took
44 min 34 s. Clean-run step times: features 36.3 s, baseline 2.3 s, train_evaluate 669.4 s, stretch 467.2 s,
baseline_sensitivity 9.0 s, explanations 30.2 s.

## 5. Maturity re-score (same rubric and weights as the audit; judgement, not accuracy)

| Dimension (weight) | Before | After | Reason |
|---|---:|---:|---|
| Data & labels (12) | 8 | 8 | unchanged |
| Geospatial/geological (12) | 8 | 8 | unchanged (S4/T1a variants studied, served unchanged) |
| Features (10) | 8 | 8 | unchanged |
| ML / PU (12) | 8 | 8.5 | PU bagging with fold-internal bags, nested option, serialized with model card |
| Spatial validation (16) | 9 | 9.5 | split checks enforced per fold; mean-fold AUC, worst fold, paired CIs; written selection rule |
| Predictive ranking (12) | 7 | 7 | served ranking unchanged; no candidate beat it reliably |
| Explainability/uncertainty (8) | 8 | 8.5 | exact IG for the ensemble; disagreement kept separate from coverage confidence |
| Efficiency (8) | 7 | 6.5 | train_evaluate +286 s; PU inference 20x Model A (not on the request path) |
| Maintainability (6) | 9 | 9 | 217 Python + 42 frontend tests; more code to maintain |
| Integration (4) | 9 | 10 | MCP server sharing the service layer; /models |
| **Weighted /100** | **80.6** | **82.4** | |
