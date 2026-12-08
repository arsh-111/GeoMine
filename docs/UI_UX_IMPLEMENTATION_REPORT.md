# GeoMine — Frontend UI/UX upgrade: implementation report

Branch `frontend/upgrade`, based on `master` at `c4b1db9`. Not merged and not pushed. The approved plan is in
`docs/UI_UX_REDESIGN_PLAN.md`. Option A was implemented: refine in place, with contextual progressive disclosure.

## A. Git

| Commit | Content |
|---|---|
| `a352dee` | Docs: approved UI/UX redesign plan |
| `5839e0e` | Phase 0: honest target ties, plain target reasons, readable map |
| `cd7d796` | Phase 1: location inspector with overview, evidence and technical details |
| `565073b` | Phase 2: grouped layers, dynamic legend, true cell outline, onboarding |
| `e461665` | Phase 3: read-only Model & validation tab |
| (this commit) | Report and before/after screenshots |

- **Frontend diff (`c4b1db9..e461665`):** 29 files, +1868 / −345.
- **Unchanged:** `src/`, `tests/`, `configs/`, `scripts/`, the Dockerfile, `docker-compose.yml`, `frontend/src/api/schema.d.ts`, `package.json` and `package-lock.json`. Verified with `git diff --name-only`.
- **No new dependencies.**
- **API schema:** `npm run gen:api` was re-run after each phase and produced no schema diff.

## B. What changed

**Phase 0 (P0)**
- **Target cards:**
  - Each card shows rank, score, a reliability badge, "N km from known deposits" and one plain reason.
  - The reason is the API's first `top_drivers` string with the points prefix, criterion code and `[source layer]` removed by `splitDriver`.
  - If the text cannot be parsed, the raw text is shown; with no drivers, the API `reason` is shown.
  - The full driver string is kept in the `title` attribute and in the inspector.
- **Ties:** a tie note built from `TargetsResponse.ranking` (shown verbatim).
  - Exact ties ("All 10 targets have the same score (100.0)") are told apart from rounding-only ties.
  - The API order is unchanged, and no precision is added.
  - The live API ties all 10 default targets exactly.
- **Filters:** a collapsed section whose summary shows the applied settings. Target spacing now comes from the API's `min_separation_km` instead of the hard-coded "20 km".
- **Opacity:** separate main-layer opacity (default 0.8, paint only) and overlay opacity sliders. At 0.8, basemap town labels are readable through the score layer.
- **Type and contrast:**
  - Base text is 14 px; nothing is below 11 px except the 9 px digit in the static legend marker.
  - The low-confidence badge colour changed from `#d55e00` to `#b34700`: white text goes from about 3.9:1 to about 5.5:1.
  - A Vitest check computes WCAG contrast for the badge, text and accent tokens straight from `styles.css`.
- **Analyst presets:**
  - Plain labels in four intent groups: about a place, targets and model performance, about the selected cell, and outside GeoMine's data.
  - `id` and `question` text are unchanged, so the eval is unaffected. Each chip keeps the question text in `title` and the Q id in `data-qid`.

**Phase 1 (P0): location inspector** (`components/location/`, with `ExplainPanel` kept as an alias)
- **Overview:**
  - Coordinates, then the score with a visually separate "regional percentile", the ruler and the ranking note.
  - Reliability comes right after the score.
  - Then three plain drivers ("… raises the score · pathway"), and four bars showing the raw 0–1 evidence value with its number.
- **Reliability block:**
  - Reasons are shown at any confidence level without expanding anything; high confidence is not assumed to mean no flags.
  - Flags without reasons are shown as flags.
  - "No reliability flags" appears only when the API returns neither reasons nor flags.
  - States that reliability is not a probability.
- **No geological classifications:** no "strong/moderate/weak" labels anywhere.
- **"Inspect evidence"** (collapsed):
  - Component evidence (0–1) and points lost in separately labelled columns.
  - The original attribution strings.
  - Missing and thin layers, distances to the nearest IOCG and any deposit, the criteria adding points, and the cell id.
- **"Technical details"** (collapsed):
  - Decomposition identity, floor and layer points.
  - GA reference and its note.
  - Model A/B, PU bagging (experimental) and PU disagreement, the refit spread and notes.
  - Provenance and versions.
- **Map/inspector mismatch:** when the map shows another layer, a note says the inspector shows the served geological baseline.
- **Tab name:** the inspector tab "Explain" is now "Location".

**Phase 2 (P0/P1)**
- **Grouped layer controls:**
  - Groups: Prospectivity, Mineral-system components, Model comparison, and Reliability and uncertainty.
  - In Model comparison, PU bagging sits below an "Experimental, not selected for serving" note.
  - Coverage is visible; refit spread and PU disagreement sit under "Advanced uncertainty".
  - Model comparison and Advanced uncertainty start collapsed and open by themselves when they hold the active choice.
- **Dynamic legend:**
  - Shows the active layer's ramp and its own note: the ranking note for score and model layers, and "Evidence value 0–1 …; not a probability" for components.
  - Coverage and uncertainty keys never carry the ranking note.
  - "About this layer" holds the API description.
  - Keys for IOCG deposits, other deposits, ranked targets and the selected location.
  - Overlay keys stay visible when the legend is collapsed.
- **Selected location:**
  - A magenta crosshair, distinct from the pink IOCG rings and the dark target discs.
  - Plus the **true 2 km cell outline**, computed in `lib/grid.ts` from `/meta.grid` and an ellipsoidal inverse Albers projection (EPSG:3577, Snyder 1987).
  - The projection is tested against cell centres returned by `/explain` for `c_319_304` and `c_318_305`, matching to < 1e-7°.
  - The outline is drawn only when `/meta` loaded; the crosshair is always shown.
- **Onboarding:**
  - The idle location panel explains how to start.
  - It shows the region's reliability mix from `/meta`: high 16 % / medium 48 % / low 36 % of 191,718 cells, worded as not the chance of a deposit.
  - If `/meta` fails, only this summary disappears (tested at app level).
- **Narrow screens (≤1000 px):** the order is map, then targets, then inspector.
- `getMeta()` was added to the typed client (permitted by the brief).

**Phase 3 (P1): Model & validation tab** (read-only; `/meta` and `/health`)
- **Served model:** label and version from `/health`, plus the API interpretation.
- **Test design:** method, deposits tested (28), positive cells (25) and the primary metric.
- **Validation table:**
  - Leads with capture@10 and **pooled out-of-fold AUC**, each with its CI.
  - "More metrics" holds capture@5/@20, **mean-fold AUC** (the selection metric) and **worst-fold AUC**; captions explain how the three AUCs differ.
  - GA rows are marked "*" with the API's `ga_caveat`.
- **Model selection:** each candidate's gain in mean-fold AUC, with its CI and the failed checks.
  - Checks are worded from a fixed lookup; an unknown id is shown raw.
  - Example: Model B gains +0.029 but has no exact layer-level attribution.
- **Limitations:** built from API facts only; curves, ablations and failure analysis point to REPORT.md.
- **No hard-coded metrics:** `lib/meta.ts` parses the untyped dict defensively.
- **Failure handling:** loading and failure are local to the tab.

## C. Before / after

**Captures:**
- **Before:** `docs/ui_upgrade/before/`, from the `master` build on :8081.
- **After:** `docs/ui_upgrade/after/`, from the upgraded Docker image on :8082 against a deterministic-provider API.

| Before | After |
|---|---|
| `01_initial.jpg` | `01_initial.jpg` (onboarding, compact legend, tie note) |
| `02_target1_selected.jpg` | `02_target1_selected.jpg` (plain cards, overview, crosshair + outline) |
| `03_low_confidence_cell.jpg` | `03_low_confidence_cell_keyboard.jpg` (c_319_304: score 76.0, p96, **low**; reasons shown unexpanded; selected with keyboard Enter) |
| `04_layers_and_ask.jpg` | `04_ask_grouped_presets.jpg`, `07_layers_coverage_zoom6_after_citation.jpg` |
| — | `05_ask_q8_reliability_answer.jpg`, `06_ask_q10_refusal.jpg`, `08_model_validation.jpg`, `09_narrow_900px.jpg` |

**Viewport:**
- The Chrome window is limited by a 1536×816 screen.
- Before-shots used a 1528×698 viewport. After-shots are 1528×650, because the window did not return to its earlier height after a resize test.
- 1280×800 and 1440×900 could not be produced.
- The narrow layout was checked inside a 900 px iframe; media queries use the iframe width.

## D. Regression results (executed)

| Check | Baseline (before) | After Phase 3 |
|---|---|---|
| `npx vitest run` | 7 files, 43 passed | **12 files, 79 passed** |
| `npx tsc -b --noEmit` | exit 0 | exit 0 |
| `npx eslint .` | exit 0 | exit 0 |
| `npm run gen:api` | — | no schema diff |
| `docker build -t geomine-frontend:upgrade frontend` | — | built |
| nginx `/api` proxy in the built image (`/api/health`, `/api/meta`) | — | 200 |

**How the original tests changed:** all 43 kept their behaviour. Selectors were updated only where the UI text changed:
- chip labels are now selected via `data-qid`;
- the "Count" field is now "Number of targets", inside an opened disclosure;
- the tab name is now "Location";
- the overview drivers are now plain text, with the original string asserted under "Inspect evidence".

**New tests cover:**
- driver parsing and its fallbacks;
- exact ties versus rounding-only ties;
- filter disclosure;
- main and overlay opacity (MapView with a stubbed MapLibre; paint-only);
- token contrast;
- preset ids and text unchanged;
- reliability visibility rules;
- score versus attribution separation;
- technical-details disclosure;
- the map/inspector note;
- grouped layers and auto-open;
- the dynamic legend;
- onboarding with `/meta` loaded and failed;
- `/meta` failure isolated at app level;
- the projection against API centres;
- validation parsing (including malformed input);
- the model panel: metrics, AUC types, selection reasons, and loading/failure.

Visibility is asserted with `toBeVisible()` where a disclosure is involved.

**Browser scenarios run** (Docker image, deterministic API, no Groq calls):
- initial load with onboarding;
- target selection, which pans the map and explains;
- a high-confidence cell with no flags;
- a low-confidence cell with a high score;
- keyboard Enter on the map;
- component layer with its legend and the inspector note;
- coverage overlay at zoom 6;
- crosshair readable at zoom 6, and outline at zoom 11;
- Model comparison group;
- Q8 and Q10 presets: grounded, provider badge, policy guard, conversation kept;
- citation → Location with focus on "Back to answer";
- Model & validation tab;
- rail collapse resizing the map (canvas 896 → 1124 px);
- 900 px layout order.

Not run: a medium-confidence cell was seen in development but not captured, and 1280×800 / 1440×900 could not be produced (see C).

## E. Feature preservation (original brief)

| Requirement | Status |
|---|---|
| Score map, deposit overlay, click-to-explain | kept |
| Ranked target list that pans/zooms the map | kept |
| Toggles for the 4 components | kept, now grouped |
| Per cell: score, percentile, component contributions, top-3 plain drivers, coverage/reliability | kept; contributions (points lost) under "Inspect evidence", raw evidence bars in the overview |
| Coverage/uncertainty never hidden | coverage badge and reasons in the overview; coverage overlay key stays visible when the legend is collapsed |
| Legend says "relative ranking, not probability" | on score and model layers; components get an evidence note instead |
| Analyst: grounded/ungrounded, provider, fallback, policy guard, unsupported numbers, citations, tool trace, history | unchanged code paths; only preset labels and layout changed |
| Analyst routing, grounding, providers, retries, history limits, MCP, injection protection | not touched (no backend change) |
| GA attribution in the footer | unchanged |
| API boundary: UI reads only `/api` | kept; `getMeta()` uses the existing endpoint |

## F. Limitations and open points

- **No WCAG claim.** Token contrast was computed and checked in Vitest and in the built page. There was no screen-reader or axe audit, and no contrast check of text over map imagery.
- **Outline edges are straight lines** between projected corners. The error at 2 km is far below a pixel; this is a documented shortcut in `lib/grid.ts`.
- **The outline will not line up exactly with raster pixels**, because the PNG overlays are Web-Mercator resamples of the grid. The projection test against `/explain` is the reference.
- **Initial map view on narrow screens:** the map fits the data bounds before the layout settles, so the data sits left of centre until the user pans. Not fixed.
- **The confidence legend colour** comes from `/layers`, so the PNG still uses `#D55E00` for "low"; only the UI badge was darkened. Changing the PNG is a pipeline change and is out of scope.
- **Screenshot sizes:** before/after differ slightly in height (698 vs 650 px); see C.
- **Phase 4 not started:** no new endpoints, basemaps, routes, docking or charts, as instructed.
- **Backend bugs:** none found during this work.

## G. Diff summary (frontend/src)

- **New files:**
  - `components/location/{LocationPanel,LocationOverview,ReliabilityBlock,EvidenceDetails,TechnicalDetails,Onboarding}.tsx`
  - `components/ModelPanel.tsx`
  - `lib/{targets,grid,meta}.ts`
  - tests: `lib/targets.test.tsx`, `lib/grid.test.ts`, `components/{MapView,ModelPanel,phase2}.test.tsx`
  - fixture: `test/fixtures/meta.json`, captured from the live API
- **Changed:**
  - `App.tsx`: meta loading, the cell outline, the third tab, opacity state, tie metadata.
  - `TargetList.tsx`, `LayerControls.tsx`, `Legend.tsx`, `MapView.tsx`, `AskPanel.tsx`.
  - `ExplainPanel.tsx`, now an alias.
  - `lib/format.ts`: `splitDriver`, `fmtKm`, `fmtPointsLost`.
  - `api/client.ts`: `getMeta`.
  - `styles.css`.
  - Existing tests: selector updates only (see D).

## H. Addendum (after review): identical target scores and the stale UI

- **Identical scores.** 1,570 cells (0.8 % of the region) have a baseline score of exactly 100:
  - In each of them, all four components equal 1.0, because the fuzzy-OR (`1 − ∏(1 − sₖ)`) is exactly 1 as soon as one criterion is at full membership.
  - So any top-N list (10, 20, 30, 50) shows only 100s.
  - The order was already deterministic: Model A percentile, then refit spread, then cell id. Those values just weren't returned.
- **Fix chosen by the user ("show tie-breaks"):**
  - The `/targets` API now returns `tiebreak_model_A_percentile` and `tiebreak_refit_pct_std` for the baseline ranking, both optional and both additive.
  - Tied cards show "Tie broken by Model A p99.97 · refit spread ±0.06".
  - Scores, the order and all validation metrics are unchanged. The pipeline was not re-run.
- **This is a backend change** (`src/api/schemas.py`, `src/api/services.py`, `tests/test_api.py`), unlike Phases 0–3:
  - Backend: 240/240 pytest pass and ruff is clean.
  - Frontend: 80/80 Vitest pass; tsc and eslint pass.
  - `openapi.json` and `schema.d.ts` were regenerated.
- **Not done:** removing the saturation itself, i.e. a baseline model change. It would change every score and need re-validation.
- **Stale UI after deploys.** `index.html` was served without `Cache-Control`, so browsers kept an old copy that pointed at old bundles. `nginx.conf` now sends `Cache-Control: no-cache` for `/`; hashed assets stay immutable. Browsers that cached the old page need one hard refresh.
