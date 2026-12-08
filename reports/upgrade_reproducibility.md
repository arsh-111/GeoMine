# Upgrade: uncached clean-clone reproducibility run (2026-12-07)

**Result: passed.** A fresh `git clone --branch upgrade/mlpipeline` (commit `be5f796`, no `data/`) into
`D:\AgenticAI\geomine-clean-upgrade`, a fresh image built from it (`geomine-pipeline-clean`, `pixi install
--locked`), and `python scripts/run_all.py` from raw downloads to every artefact. All 15 steps exited 0.

- **Wall time:** 2,881 s (48 min 01 s). **Peak memory:** 2,095 MB (largest child process; the inventory/
  layer-audit GDAL steps; the ML steps peak at ~0.97 GB).
- **Downloads:** all 6 GA files status `ok` (HTTP 200, expected size, SHA-256 matching `configs/data_sources.yaml`).
  `data/` = 4.9 GB after extraction.
- **Dimensions:** 191,718 valid cells of 2 km (EPSG:3577); 31 features (30 in the ML models); 25 positive cells
  (28 strict IOCG deposits in the grid); 5 outer folds x 5 test positives; overlays 1044 x 961 px.

| Step | Seconds | Step | Seconds |
|---|---:|---|---:|
| download | 180.2 | ga_reference | 70.6 |
| smoke | 2.7 | train_evaluate | 669.4 |
| inventory | 1122.1 | failure_analysis | 14.3 |
| layer_audit | 262.3 | stretch | 467.2 |
| grid | 2.4 | baseline_sensitivity (new) | 9.0 |
| labels | 3.9 | explanations | 30.2 |
| features | 36.3 | layers | 7.2 |
| baseline | 2.3 | | |

## Comparison with the development build (SHA-256 of every file)

| Compared | Result |
|---|---|
| `data/processed/*` (9 files) | 9/9 byte-identical |
| `data/outputs/*` incl. `models/` (incl. `model_PUBAG.joblib`) and `layers/` (25 files) | 22/25 byte-identical |
| the 3 others: `manifest.json`, `models/model_card.json`, `validation_meta.json` | differ **only** in `created_utc`, `train_s`, `peak_rss_mb` and CV seconds (timing/memory fields) |
| `reports/validation.md`, `reports/baseline_sensitivity.md` | identical except the training-time / runtime columns |
| `reports/download_manifest.json` | identical except `downloaded_at_utc` |

Every score, fold assignment, metric, CI, selection outcome and model file reproduces exactly; the served model is
`baseline` in both builds.
