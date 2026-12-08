# ML pipeline upgrade: PU bagging, selection rule, MCP server

Branch `upgrade/mlpipeline`. The research notebook `Colab/GeoMine_Complete.ipynb` was a reference only. Nothing
from it is imported; the PU-bagging idea was re-implemented inside this repo's leakage-safe pipeline.
Results: `reports/validation.md` (sections "Model selection", "PU bagging", "Exploratory") and
`reports/baseline_sensitivity.md`. Before/after benchmarks: `reports/upgrade_benchmarks.md`.

## 1. What was added

| Piece | File | Role |
|---|---|---|
| `PUBaggingLR` | `src/models/pu_logistic.py` | 20 Model-A pipelines (impute + missing flags, standardise, L2 LR, `class_weight="balanced"`), each on all training positives + a 20:1 random sample (without replacement) of the training fold's PU background. Score = mean member log-odds; disagreement = std of member log-odds. |
| Selection rule | `src/models/selection.py`, `configs/cv.yaml: selection`, `docs/model_selection_protocol.md` | Mechanical rule written before the experiments; decides whether the served score may change. |
| Split checks | `scripts/train_evaluate.py: split_checks` | Every outer fold: no shared cell or block between train and test, min train-test distance >= buffer; the run aborts otherwise. |
| Baseline sensitivity | `scripts/baseline_sensitivity.py` | Exploratory: arithmetic / soft geometric / notebook-style geometric aggregation, and S4/T1a variants A/B/C. |
| Ensemble attribution | `src/explanations/ml_attrib.py: ensemble_integrated_gradients` | Exact integrated gradients from a declared reference cell, averaged over members. |
| Model card | `data/outputs/models/model_card.json` | Feature schema, parameters, per-fold training details, datasets + checksums, library versions, git commit, validation, selection outcome. |
| Shared service | `src/api/services.py` (`models`, `targets(model=)`, `feature_importance`) | One implementation used by REST, analyst tools and MCP. |
| REST | `GET /models`, `GET /targets?model=model_PUBAG` | Model list with roles and metrics; PU-ranked targets. |
| Analyst | `get_model_metrics` tool, `get_targets(model=)`, PU fields in `explain_cell`, `models` intent | Answers "which model / how good is PU bagging" from tool output (grounded). |
| MCP | `src/mcp_server.py`, compose profile `mcp` | FastMCP (official `mcp` SDK 1.30, pinned `<2`) over stdio or streamable HTTP. |
| UI | layer `model_PUBAG`, overlay `pubag_disagreement`, Explain panel rows | Minimal: shows PU percentile, member disagreement and PU drivers; says which model the map shows. |

## 2. Method details

**PU assumptions.** Known IOCG cells are positives. Every other cell is *unlabelled*, never a negative. Background =
unlabelled training-fold cells more than 10 km from any training positive (`exclusion_m`), so members are not
taught that the immediate surroundings of a deposit are "background". Bags are drawn from those rows only, inside
each outer fold (`fit_model("PUBAG", X, train, ctx, cfg)` -> `training_rows(train, ctx)`); the test fold and the
buffer ring are never seen. `tests/test_pu_bagging.py::test_members_see_only_training_fold_pu_background` asserts
this on every member.

**Hyperparameters.** Headline: fixed `C = 1`, 20 members, 20:1 ratio, seed from `configs/cv.yaml`. Nothing was
tuned on outer folds. Nested spatial CV is feasible (inner 3-fold spatial CV over `model_a.C_grid` inside each
outer training fold, `PUBAG_nested`); it and the C sensitivity run (`sensitivity_C`) are reported as exploratory
only and cannot change the served model (protocol §5).

**Features.** The 30 Model-A layers (T1a dropped as an exact duplicate of S4; `features.yaml: duplicate_of`).
No GA potential map and no deposit-derived layer (guard: `tests/test_layer_audit.py::test_no_ga_potential_or_deposit_layer_is_a_feature`).

**Explanation.** Each member is linear in the standardised, imputed features `z(x)`, so integrated gradients from
the reference `r` are exact: `IG_j = coef_j * (z_j(x) - z_j(r))`. Averaging over members gives contributions that
satisfy `sum_j IG_j + F(r) = F(x)` (completeness), with `F` the mean member log-odds. The reference `r` is
the per-layer median over all valid cells (declared in the model card). Missing-indicator contributions are folded
into their layer. Checked to 1e-6 in `build_explanations.py` and in tests. These are contributions relative to a
typical cell, not geological causes.

**Four different things the UI/API show (not interchangeable):**
- *component scores* - baseline fuzzy-OR values in [0, 1] per mineral-system component;
- *contributions* - exact additive pieces of one cell's score (baseline points / PU log-odds);
- *importance* - mean |contribution| over all cells (`get_feature_importance`), an association with the ranking;
- *ensemble disagreement* - std across the 20 members (sampling variability of the background); **not calibrated
  predictive uncertainty** and not data coverage;
- *survey confidence* - coverage/reliability flags (missing or thin layers), independent of any model.

## 3. Reproduce

```powershell
docker build --target pipeline -t geomine-pipeline .
docker build --target api -t geomine-api .
docker run --rm -v "${PWD}:/app" geomine-pipeline python scripts/run_all.py         # full, ~1 h
docker run --rm -v "${PWD}:/app" geomine-pipeline python scripts/run_all.py --only train_evaluate failure_analysis uncertainty ablations baseline_sensitivity explanations layers
docker compose up                                                                   # API :8000, UI :8080
```

## 4. Load the PU model yourself

```python
import joblib, json
m = joblib.load("data/outputs/models/model_PUBAG.joblib")      # PUBaggingLR (needs this repo on PYTHONPATH)
card = json.load(open("data/outputs/models/model_card.json"))
cols = m.feature_names_                                        # == card["features"]["columns"], same order
logodds = m.decision_function(X[cols].to_numpy())              # ranking value; NOT a probability
spread = m.disagreement(X[cols].to_numpy())                    # member std (not calibrated)
```

## 5. MCP server

```powershell
docker compose --profile mcp up mcp                         # streamable HTTP: http://localhost:8001/mcp
docker run --rm -i -v "${PWD}/data:/app/data:ro" geomine-api python -m src.mcp_server   # stdio
```

Tools: `get_health, get_metadata, get_cell, explain_cell, get_targets, compare_regions, get_layer,
get_model_metrics, get_feature_importance, ask_analyst`. Each calls `src.api.services` (through the analyst
`Toolbox` for argument validation) or the analyst itself, so MCP numbers equal REST numbers
(`tests/test_mcp_server.py` checks this over a real stdio session). The separate `geomine-mcp` image found on this
machine (built from another project at `D:\GeoMine`) was inspected but is not used or modified.

## 6. Analyst configuration

Unchanged: `LLM_PROVIDER=deterministic` (default, offline), `ollama`, or opt-in `groq`; see README. New intent
`models` routes questions about available/served models or PU bagging to `get_model_metrics`.

## 7. Rollback

- Code: every change is in separate commits on `upgrade/mlpipeline`; `git revert <sha>` or leave the branch
  unmerged. `master` is untouched.
- Images: the pre-upgrade images are tagged `geomine-pipeline:pre-upgrade` and `geomine-api:pre-upgrade`.
- Artefacts: the served score did not change. Removing `model_PUBAG.joblib` and the PU columns is not needed for
  rollback: the old code ignores them. To regenerate pre-upgrade artefacts exactly, run step 1 from commit `4e9fbcb`.
