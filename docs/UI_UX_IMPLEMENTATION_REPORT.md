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

## I. UI Simplification V2: reduce cognitive load

Principle: show what the user needs now, reveal more on request, never hide consequential scientific warnings. Presentation layer only. The backend, API contract, models, target order, tie-break method and analyst are unchanged, and nothing was added to the dependencies.

### I.1 What left the default views, and where it went

| View | Removed from the default view | Now in |
|---|---|---|
| Targets | Per-card driver text, per-card tie-break values ("Tie broken by Model A p… · refit spread ±…"), ranking rule, always-open filter form | Reason: row tooltip + accessible description, and in full in the Location inspector. Tie-break values + verbatim API ranking rule: one **"How are they ordered?"** disclosure under a single tie note. Filters: collapsed `<details>` whose summary states the current filter. |
| Location | Percentile ruler, cell id, model versions, GA values, Model A/B/PU values, decomposition, visible status text | **Inspect geological evidence** (component table, original attribution drivers, missing/thin layers, distances, criteria), **Compare predictions** (Model A, Model B, experimental PU bagging + drivers, refit spread, member disagreement, GA reference, caveats), **Advanced technical details** (decomposition identity, no-evidence floor, layer points, cell id, version hashes, attribution methods). Status text stays in the sr-only `aria-live` region. |
| Model & validation | Full metric table with CIs, CV parameters, candidate table with failed checks, version hashes | **Compare models** (capture@10 + pooled AUC per method, GA marked \*), **Detailed validation** (definitions of capture@x, pooled AUC, mean-fold AUC = selection metric, worst-fold AUC; button opens the full table in a wide native `<dialog>`), **Model selection and methodology** (CV method, selection metric, rule, candidate gains with CIs and failed checks, versions). |

Still in the default views: rank/score/reliability/distance per target, selected-row state linked to map markers; coordinates, score, regional percentile, reliability badge **with every warning at every confidence level**, 3 drivers (full text, component, direction), 4 evidence bars with values, nearest-deposit distances, "Ask analyst" (switches to the analyst tab with this cell as context), the map-model note; active model, method sentence, capture@10, pooled AUC, deposit and cell counts, why the baseline is served, limitations.

### I.2 Scientific-preservation audit

- **Capture denominator verified** in `src/models/evaluate.py`: the mean over *positive cells* (25), with ties counted at expected value. The V1 caption "share of known deposits" was wrong; it now reads "share of the 25 cells containing known IOCG deposits". The 28 deposits are reported separately.
- **Baseline vs ML**: the text does not claim the baseline wins. It is generated from `/meta.validation.selection`: "Model B … scored higher on mean-fold AUC (+0.029) but was not selected: no exact layer-level attribution"; Model A and PU bagging "did not improve mean-fold AUC". A test asserts that no "outperforms" wording appears.
- **Ties**: the tie note says ties exist and that "their order uses secondary ranking criteria". Values are shown only as the API returns them (2 decimals), only for exactly tied targets, and tied scores are never given invented differences. Exact and rounded-only ties stay distinct ("show 98.4 after rounding; their scores differ slightly").
- **Score 100**: "Top of the 0–100 scale, which other cells can share. A relative ranking, not certainty of a deposit."
- Kept: the GA caveat, the PU/unlabelled AUC bias, the small-sample limitation, "relative ranking, not probability" (header, legend, inspector), the footer attribution, and the four component toggles.

### I.3 Components touched

`TargetList.tsx` (rewritten), `lib/targets.ts` (`tieNote` wording), `location/{LocationOverview,LocationPanel,ReliabilityBlock,EvidenceDetails,TechnicalDetails}.tsx`, new `location/ComparePredictions.tsx`, `ModelPanel.tsx` (rewritten), `App.tsx` (`onAsk`, unused ramp removed), `styles.css`. Layout fix: `.tabpanel { position: relative }`. Without it, absolutely positioned `.sr-only` text inside an opened disclosure escaped the scroll container and made the whole page scroll (document height 1048 against a 651 viewport; now 651).

### I.4 Before / after (1528 × 651 viewport, same states)

| State | Before | After |
|---|---|---|
| Targets idle | ![](ui_upgrade/v2_before/01_targets_idle.jpg) | ![](ui_upgrade/v2_after/01_targets_idle.jpg) |
| Target 1 location | ![](ui_upgrade/v2_before/02_target1_location.jpg) | ![](ui_upgrade/v2_after/02_target1_location.jpg) |
| Low-confidence cell | ![](ui_upgrade/v2_before/03_low_confidence_location.jpg) | ![](ui_upgrade/v2_after/03_low_confidence_location.jpg) |
| Model & validation | ![](ui_upgrade/v2_before/04_model_validation.jpg) | ![](ui_upgrade/v2_after/04_model_validation.jpg) |
| Full validation dialog | none | ![](ui_upgrade/v2_after/05_full_validation_dialog.jpg) |

Scroll height of the inspector panel (visible height 544 px in the after-measurement): Location high-confidence target 764 → 722 (overview incl. "Ask analyst" ends at 570); low-confidence cell 889 → 808; Model tab 1631 → 779. Targets visible without scrolling: 8 of 10 (V1 cards: 2 full cards plus part of a third).

### I.5 Tests and checks (executed)

- `npx vitest run`: **86 passed / 86** (12 files). New or rewritten tests cover: default target row content and accessible reason; the tie note (exact maximum, exact below maximum, rounded-only); "How are they ordered?" collapsed then visible, with the verbatim rule and per-target values; no disclosure without exact ties or without API values; default Location content; a score of 100 not read as certainty; warnings visible at low and high confidence; each of the three disclosures collapsed then holding its content; "Ask analyst" callback; sr-only live status; model overview (cell denominator, pooled AUC, 28/25); selection wording; limitations; the four metric definitions; dialog open/close with full CIs; methodology and versions; loading/error states.
- `tsc -b --noEmit`: 0 errors. `eslint .`: 0 problems. `npm run gen:api`: no diff in `openapi.json` / `schema.d.ts` (API contract unchanged).
- Frontend Docker build (typecheck + lint + tests + build inside the image): passed. **One earlier build attempt failed in the test step and passed unchanged on rerun**: an intermittent test under container load, not investigated further.
- Browser smoke test on an isolated stack (API with `LLM_PROVIDER=deterministic`, frontend on :8082): targets → map pan + inspector; keyboard Enter on the map; tie disclosure; Model tab; dialog opens as `:modal` at 960 px and closes with Escape; "Ask analyst" switches tab with the cell as context; Q8 answered `grounded`, `provider: deterministic`. No question was sent to an external LLM.

### I.6 Limitations

- Target reasons are reachable by tooltip, screen-reader description and selection, but not shown as text on the row. Touch users see them only after selecting the target.
- At 651 px height the Location overview still scrolls by about 180 px. Score, percentile, reliability, warnings and drivers are above the fold; the evidence bars and "Ask analyst" are just below.
- jsdom lacks `HTMLDialogElement.showModal`; the dialog falls back to the `open` attribute there, so the modal behaviour (focus trap, Escape) is verified only in the browser.

## J. Final refinement: GIS-style target sidebar and analyst processing indicator

Frontend only: there are no changes to the backend, API contract (`npm run gen:api` gives no diff), models, ranking or tie-break rules, or analyst. No dependencies were added.

### J.1 Target sidebar (approved Option A)

- **Hierarchy:** Targets / Layers tabs (unchanged, rail collapse kept) → **Exploration targets** heading → collapsed **Filters** (summary: "10 targets · min. 10 km from deposits") → target count (`role="status"`: "Loading targets…" / "N targets") → shared-score notice → scrolling list.
- **Filters:** aligned two-column form with short visible labels "Targets" and "Min. distance (km)". Accessible names "Number of Targets" and "Min. distance from known deposits (km)" keep the visible words, via sr-only spans. Native range validation is kept (1–50, the API `max_n`; 0–500 km). The **Apply filters** button and a "How targets are selected" link open the ranking dialog. The offshore exclusion, minimum separation and post-scoring filter explanation moved into that dialog.
- **Notice:** "All N targets share a score of S." uses the count and score from the response, so neither is hardcoded. Rounded-only ties still read "… show 98.4 after rounding; their scores differ slightly." Below it, a **View ranking method** link. Without a tie there is no notice, and the link sits next to the count.
- **Ranking method dialog** (native `<dialog>` via a shared `useDialog` hook that the Model tab's validation table now uses too): why scores tie, the selection rules, the API ranking rule verbatim, and a table of target, cell id, score, Model A percentile and refit spread (exact ties only), plus the caveat that tie-break values are not part of the score, not probabilities, and not differences in prospectivity. It is modal, 960 px wide and scrolls inside. Escape closes it, focus moves into it on open and returns to the opener on close.
- **List:** four aligned columns (Target · Score · Reliability · Distance). Rows are 44 px, numbers use tabular figures, separators are subtle, the header is sticky, there's a hover state and a visible focus ring, and the selected row has a blue wash with a 3 px accent bar. Reliability is an 8 px dot plus text ("High"/"Medium"/"Low") in the existing Okabe-Ito colours. The identifier is the same numbered disc and the same text as the map marker. I kept "1" rather than the example's "01" so list and map match exactly. No drivers or tie-break values appear in rows; the reason stays as the row's accessible description and tooltip, and in full in the Location inspector.
- **Layout:** the rail is 304 px (was 264). Only the list scrolls: tabs, heading, filters and notice stay fixed, and the panel no longer scrolls as a whole. Measured at 1528 × 651: panel 544/544, list 478/378 (10 targets), with filters open list 478/274, and with 50 targets 2270/274. No horizontal overflow. Below 1000 px the rail stacks under the map and the list is capped at 60 vh (checked at 783 px wide). The map canvas follows the rail (856 → 1124 → 856 px on collapse and expand).
- **Fixes found while verifying:**
  - Absolutely positioned sr-only reason spans made the panel itself scroll, giving nested scrollbars. Fixed with `.target-scroll { position: relative }`.
  - A slower, older `/targets` response could overwrite a newer one. `App.loadTargets` now drops stale responses.

### J.2 Analyst processing indicator

- On submit, the question appears at once, followed by a "GeoMine Analyst" turn with three staggered pulsing dots and "Preparing your answer…".
  - The animation is CSS only: a 1.2 s `dot-pulse` with 0.15 s stagger in the accent colour.
  - Under `prefers-reduced-motion` the dots are static.
- **Lifecycle:** this is the existing turn `status: "loading"`, with no second loading flag and no timer. The indicator is replaced in place by the answer, an error, a fallback answer, a policy-guard answer, or an ungrounded answer with its warning.
- **Safety:**
  - Ask and the preset chips stay disabled while a request is pending, and the input guard ignores scripted submits.
  - Typing the next question is still allowed, and the typed text survives.
  - The map and selection stay usable.
  - The context cell is captured at submit time.
- **New conversation** now also works while a request is pending: a conversation counter drops the late answer, so no stale indicator or answer appears. The request itself is not aborted (the API has no cancel).
- **Scrolling:** on submit, the pending turn is scrolled into view with `block: "nearest"`. When the answer arrives, nothing scrolls, so a user reading older turns is not moved.
- **Accessibility:** one sr-only `role="status"` reads "Preparing your answer…" once, with no per-frame announcements. The dots are `aria-hidden`, the pending turn is `aria-busy`, and focus is never moved.

### J.3 Before / after (1528 × 651 viewport)

| State | Before | After |
|---|---|---|
| Filters collapsed | ![](ui_upgrade/final_before/01_sidebar_filters_collapsed.jpg) | ![](ui_upgrade/final_after/01_sidebar_filters_collapsed.jpg) |
| Filters expanded | ![](ui_upgrade/final_before/02_sidebar_filters_expanded.jpg) | ![](ui_upgrade/final_after/02_sidebar_filters_expanded_list_scrolled.jpg) (list scrolled: sticky header) |
| Selected target | ![](ui_upgrade/final_before/03_selected_target.jpg) | ![](ui_upgrade/final_after/03_selected_target.jpg) |
| Ranking method dialog | inline table in sidebar | ![](ui_upgrade/final_after/04_ranking_method_dialog.jpg) |
| Analyst processing | grey skeleton bar (not captured: the :8081 app uses Groq, so no question was sent there) | ![](ui_upgrade/final_after/05_analyst_processing.jpg) ![](ui_upgrade/final_after/05b_analyst_processing_detail.png) |
| Analyst completed | n/a | ![](ui_upgrade/final_after/06_analyst_completed.jpg) |
| Analyst error | n/a | ![](ui_upgrade/final_after/07_analyst_error.jpg) |

### J.4 Tests and verification (executed)

- `npm run test`: **99 / 99 passed** (was 86). `npm run typecheck`: 0 errors. `npm run lint`: 0 problems. `npm run gen:api`: no diff. The frontend Docker image build (typecheck + lint + tests + build) passed. `git status` shows no changes under `src/`, `configs/` or the API types.
- **New sidebar tests:** row content and reliability dot plus text; 5 / 10 / 20 / 50 targets in API order with the count from the response; selected-row highlight; exact and rounded ties (score not hardcoded); dialog open from the notice, API rule verbatim, tie-break values and cell ids, Escape, Close, focus restoration; no table without exact ties or without API values; loading, empty and error states; filter collapse, short labels, submission and range validation.
- **New analyst tests** use a deferred fetch, so the indicator follows the real pending request:
  - the indicator and user message are visible immediately and stay while the request is pending;
  - duplicates are blocked, but typing is allowed;
  - the answer replaces the indicator;
  - API error and network failure;
  - timeout fallback plus ungrounded, with no success badge;
  - policy guard;
  - New conversation while pending drops the late answer;
  - state survives a tab switch.
- **Browser (:8082, API with `LLM_PROVIDER=deterministic`; `/api/ask` delayed 5 s or failed by an in-page fetch wrapper only for observation):**
  - The indicator is visible, animated (`dot-pulse`) and scrolled into view; Ask and chips are disabled.
  - The answer is grounded with provider deterministic; a tab switch mid-request completes correctly; a simulated network failure shows "The API is unreachable…" and re-enables the chips.
  - The sidebar, dialog, rail resize and narrow layout were checked as above.
  - Nothing was sent to Groq or any other external provider.

### J.5 Limitations

- The reduced-motion rule was not toggled in a browser (no OS setting was changed). It is CSS only and is verified by reading the stylesheet.
- On touch devices there is no hover tooltip, so the one-line reason appears after selecting a target, in the Location inspector.
- "New conversation" does not abort the in-flight HTTP request; it only discards its result.
- No screenshot was captured of the narrow layout (the screenshot timed out); its measurements are recorded above.
