# GeoMine — UI/UX audit and simplification plan

Status: **proposal, awaiting approval. No application code has been changed.**
Date: 2026-12-08. Scope: `frontend/` only. Backend, pipeline, models, API contract and Docker set-up are out of scope.

## How this audit was done

| Evidence | What was inspected |
|---|---|
| Source code | Every file in `frontend/src` (about 1,600 lines without the generated `schema.d.ts`), plus `styles.css`, `vite.config.ts` and `nginx.conf` |
| API payloads | Test fixtures in `frontend/src/test/fixtures/`, and live calls to the running API (`/health`, `/meta`, `/layers/score/meta`) |
| Rendered UI | The running Docker build at `http://localhost:8081`, in Chrome with a 1568 × 750 px viewport. Four states were observed: initial load, target 1 selected, Layers tab with the Ask analyst tab open, and the thin-coverage cell `c_319_304` (19.812°S, 138.607°E) |
| Test baseline | `npx vitest run`: 7 files, **43 tests passed**. `npx tsc -b --noEmit`: exit 0. ESLint was not run |
| Requirements | UI requirements in `CLAUDE.md` §10 and §13. The original brief was not available beyond what CLAUDE.md quotes |

What was not done:
- **No analyst question was sent.** The live API runs with `LLM_PROVIDER=groq`, so each question would send data to Groq. The analyst answer view is assessed from code, tests and fixtures only.
- **No screen-reader, mobile-device or automated accessibility (axe) test.** Contrast figures below are computed from the CSS colour values, not measured with a tool.
- In the tables, **Observed** means seen in the running UI or read in the code. **Inferred** means a reasoned expectation that was not tested.

---

## 1. Executive summary

The UI already meets every mandatory capability. It is map-first, with a collapsible left rail, a floating legend, an inspector on the right with "Explain" and "Ask analyst" tabs, keyboard-operable tabs, loading and error states, and the attribution footer. The problem is that everything sits at the same level. A first-time user sees, side by side:
- raw criterion codes (`P2a`, `T1a`, `D1b`);
- a deduction column with no heading (`+0.0 pts`);
- a formula ("Score = 100 − component deductions = 1.0 (no-evidence floor) + layer points");
- GA reference values;
- three comparison models;
- acceptance-test labels ("Q10 Probability (refused)").

Several issues are not cosmetic. They can lead a user to a wrong conclusion:
1. **Ties presented as a ranking.** Targets 1–5 all show `100.0 p100`. The tie-break rule (`targets.ranking`: "baseline score desc; ties: Model A percentile desc, refit spread asc, cell id") is returned by the API but never shown, so the order looks like real model resolution.
2. **The basemap disappears under the score.** The score raster is drawn at opacity 1, and the opacity slider only affects overlays. At zoom 9 the town label "Tennant Creek" is barely legible under the raster.
3. **Reliability reasons sit below the fold.** A "low confidence" badge appears next to `p96`, but the reasons come after components and drivers.
4. **Component scores and deductions are mixed up.** The bars show the component score (0–1), and the unlabelled column next to them shows a deduction in points.

**Proposed approach: refine in place, using progressive disclosure inside the existing layout.**
- Keep the three-column grid, the components and the API.
- Restructure the explanation panel into three levels: an overview, inspection details, and technical details.
- Show plain-language drivers the API already returns.
- Make ties and reliability explicit.
- Group the layer list by role.
- Add one read-only "Model & validation" view that reads the existing `/meta` endpoint.

No new dependency, no API change, and no global Basic/Advanced switch.

The minimum viable redesign is Phases 0–1 in §9, about 1.5 days.

---

## 2. Existing frontend architecture

### Stack

| Area | Current choice | File |
|---|---|---|
| Build | Vite 8 with `@vitejs/plugin-react`; dev proxy from `/api` to `:8000` | `frontend/vite.config.ts` |
| UI | React 19 with function components and hooks; no UI kit | `frontend/src/**` |
| Map | `maplibre-gl` 6, OSM raster basemap, image sources for 2 km PNG overlays, GeoJSON for deposits, DOM markers for targets | `src/components/MapView.tsx` |
| API client | `openapi-fetch` with types generated from `openapi.json` (`npm run gen:api`); the only place that calls the backend | `src/api/client.ts`, `src/api/schema.d.ts` |
| State | Local `useState` in `App`, plus `useReducer` for the selection state machine, which drops stale responses; no global store | `src/App.tsx`, `src/state/selection.ts` |
| Styling | One global stylesheet with CSS custom properties ("survey sheet" tokens, Okabe-Ito colours, a 4 px spacing scale) | `src/styles.css` |
| Serving | nginx serves the build and proxies `/api` | `frontend/nginx.conf`, `frontend/Dockerfile` |
| Tests | Vitest, jsdom and Testing Library: 43 tests in 7 files | `src/**/*.test.ts(x)` |

### Component hierarchy (as built)

```
App                                   src/App.tsx
├─ header (brand, region, 2 tags)     inline in App
├─ banners (startup error, basemap)   inline in App
├─ aside.rail (collapsible)
│   └─ Tabs "Targets | Layers"        components/Tabs.tsx
│       ├─ TargetList                 components/TargetList.tsx
│       └─ LayerControls              components/LayerControls.tsx
├─ main
│   ├─ MapView                        components/MapView.tsx
│   └─ Legend (floating)              components/Legend.tsx
├─ aside.inspector
│   └─ Tabs "Explain | Ask analyst"
│       ├─ ExplainPanel               components/ExplainPanel.tsx (PercentileRuler inside)
│       └─ AskPanel                   components/AskPanel.tsx (Result inside; AnswerText from lib/answer.tsx)
└─ Footer                             components/Footer.tsx
Helpers: lib/format.ts (RANKING_NOTE, formatters, error text), lib/legend.ts (BASE_LAYERS, OVERLAY_LAYERS, legend parsing)
```

### Data flow

1. On mount, `App` calls `getHealth`, `getLayers` and `getDeposits` in parallel. Any failure shows the startup banner.
2. `getTargets(10, 10)` loads the target list.
3. A map click, pressing Enter on the map, clicking a target or following an analyst citation leads to `explain(lat, lon)`. That dispatches a request to `selectionReducer`, then `getExplanation`, then `success` or `failure`. Stale responses are ignored.
4. Targets and citations also fly the map to the location and switch the inspector to "Explain". A plain map click does not switch tabs, by design, so "this cell" questions work from the Ask tab.
5. `AskPanel` keeps its own conversation (`turns`) and sends at most 6 earlier turns as `history`. `Tabs` keeps every panel mounted, so the conversation survives tab switches.

### Reusable pieces worth keeping

- `Tabs` (WAI-ARIA, arrow, Home and End keys, panels stay mounted).
- `selectionReducer`.
- `parseLegend` and `gradientCss`.
- `PercentileRuler`.
- `AnswerText` (safe light-markdown renderer that never interprets HTML).
- `errorMessage`.
- `.badge`, `.kv`, `.bars`, the skeleton classes and the CSS tokens.
- Native `<details>` is already used for the ML comparison and the tool trace.

### API data the UI receives but does not show (relevant to this plan)

| Field | Content (verified in fixtures or live API) | Use in this plan |
|---|---|---|
| `Target.top_drivers` | Plain-language driver strings, for example "+24.8 pts (pathway): P2a - within 75 km of a crustal domain boundary… [Major Crustal Boundaries]" | Target cards show the first driver in plain words instead of the code list in `reason` |
| `TargetsResponse.ranking`, `.min_separation_km` | Tie-break rule; 20 km separation | Honest tie note in the target list |
| `Explanation.coverage.dist_known_iocg_km`, `.dist_any_deposit_km`, `.offshore` | Distances in km and the offshore flag | Overview line "x km from the nearest known IOCG deposit" |
| `Explanation.interpretation` | The "relative ranking, not probability" sentence | Already covered by `RANKING_NOTE` |
| `Explanation.decomposition.component_gains`, `.layer_points` | Exact attribution in points | Technical details |
| `GET /meta` → `validation` | Per method: AUC with CI, capture at 5/10/20 % with CIs, mean and worst-fold AUC, `n_deposits_tested` (28), `n_positive_cells_tested` (25), the selection decision and the failed checks for each candidate | New "Model & validation" view |
| `GET /meta` → `confidence_counts` | high 30,105 / medium 92,630 / low 68,983 cells | One line of context: about 36 % of valid cells are low confidence |

**Not available from the API. Any of these would need a backend change and separate approval:**
- Plain names for criterion codes on their own. Today the names exist only inside driver strings. `coverage.thin_layers` is a list of codes only.
- The success-rate curve data or image.
- Ablation results.

Constraint: the UI reads only from the API (CLAUDE.md §10), so files in `reports/` must not be fetched by the UI.

---

## 3. UI/UX audit

Severity:
- **High**: can mislead or hides trust information.
- **Medium**: slows the task or adds confusion.
- **Low**: polish.

Users: **A** first-time user, **B** exploration geologist, **C** researcher or reviewer.

| # | Issue | Component/file | Current behaviour (O = observed, I = inferred) | Severity | Recommended improvement | User benefit |
|---|---|---|---|---|---|---|
| 1 | Ties look like a ranking | `TargetList.tsx` | O: targets 1–5 all read `100.0 p100 high`; the order comes from tie-breaks the UI never states | High | When several targets share a score, show one line above the list: "Targets 1–5 share the top score (100.0). Order within a tie: Model A percentile, then refit spread." Use `targets.ranking`; keep the order unchanged | A/B do not read extra precision into the order; honest by construction |
| 2 | Target reasons are codes | `TargetList.tsx` (uses `t.reason`) | O: "supported by P2a (pathway), T1a (deposition), D1a (energy)" | High | Show `t.top_drivers[0]` stripped of its points prefix (plain description plus component). Keep the codes in a `title` or under "More". No new interpretation: the text is the API's | A/B understand why a target ranks without a code lookup |
| 3 | Basemap hidden under the score | `MapView.tsx` (`raster-opacity: 1` for base layers), `LayerControls.tsx` | O: at zoom 9 place names and roads are almost invisible; the "Opacity" slider only changes overlays, and its label does not say so | High | Apply opacity to the main layer too (default about 0.8), with a separate control or one slider labelled "Map layer opacity". Paint-only change: no data, colour ramp or classification change | B can relate high cells to towns, roads and known geology |
| 4 | Reliability reasons below the fold | `ExplainPanel.tsx` | O: for `c_319_304`, "low confidence" sits next to `p96` and the three reasons appear only after components and drivers | High | Reliability summary directly under the score: badge plus the first reason, with the full list in the same block. Never collapsed when confidence is medium or low | A/B see "high rank, weak evidence" in one glance (Q8) |
| 5 | Score and deduction mixed up | `ExplainPanel.tsx` (`.bars`) | O: the component bar (0–1) and an unlabelled deduction column (`+0.0 pts`, `−17.1 pts`) share one row; "+0.0" reads as a gain | High | Overview: bars with "strong / moderate / weak evidence" text only. Detail level: a small table with headed columns "Evidence (0–1)" and "Points lost". Show 0 as "0", not "+0.0" | Removes a real misreading |
| 6 | Formula line in the main flow | `ExplainPanel.tsx` | O: "Score = 100 − component deductions = 1.0 (no-evidence floor) + layer points." | Medium | Move it to technical details, next to the exact `layer_points` table | Less noise for A/B; C still gets the exact identity |
| 7 | Everything at one level, long scroll | `ExplainPanel.tsx` | O: cell ID, score, ruler, components, formula, drivers, coverage, GA reference, ML comparison and model version in one column; GA reference is below the fold at 750 px | Medium | Three blocks: Overview (always), "Inspect evidence" (open by default for medium and low confidence), "Technical details" (closed) | Answers "how good, why, how reliable" before any scrolling |
| 8 | Raw codes in coverage | `ExplainPanel.tsx` | O: "Thin layers: S6, D3, P4" | Medium | Lead with the plain reasons (already plain text from the API); keep codes as secondary text. Proper names need an API field (P2, needs approval) | A understands the warning; C keeps the codes |
| 9 | Low-confidence badge fails contrast | `styles.css` `.badge.low` | I (computed): white on `#D55E00` ≈ 3.9:1 at 11 px bold; WCAG AA needs 4.5:1 | Medium | Darken to about `#B34700` (≈ 5:1, to be measured), or use dark text on a light orange background. Keep the Okabe-Ito hue family | Readable warning; AA for that element |
| 10 | Small type | `styles.css` (`:root` 13 px; `.small` 12 px; `.unit`, `.badge`, legend 11 px; ruler 10 px) | O | Medium | Body 14 px, secondary 12.5–13 px, nothing under 11 px; ruler marks 11 px | Less strain in a reading-heavy inspector |
| 11 | Test scaffolding shown to users | `AskPanel.tsx` `PRESETS` | O: chips "Q1 Cloncurry score" … "Q10 Probability (refused)" | Medium | Label them "Suggested questions", in plain wording, grouped as "About a place", "About the model", "About this cell". Keep all 10; keep the `Qn` id in `title` and `data-qid` for the demo and eval | A sees useful starting points, not a test plan |
| 12 | Experimental models as prominent as the primary score | `LayerControls.tsx` | O: one flat radio list mixing the primary score, 4 components, Model A, Model B and PU bagging | Medium | Groups: Prospectivity score; Mineral-system components (4); "Model comparison (experimental)" in a `<details>` with a one-line caveat. Same radio group, same values | Primary story stays primary; C still has every layer |
| 13 | Legend covers part of the study area | `Legend.tsx`, `.map-legend` | O: the 236 px legend, open by default, covers the north-west of the region at the initial fit | Medium | Compact by default: title, ramp, ranking note and symbol keys. Explanations go into "About this layer". Move it to bottom-left above the scale bar, or keep it top-left and narrower (200 px). Coverage keys stay visible (CLAUDE.md §10) | More map, same information |
| 14 | Selected marker resembles the deposit symbol | `styles.css` `.selected-marker`, `MapView.tsx` deposit layers | O: the selection is a hollow 18 px blue ring and an IOCG deposit is a hollow pink ring; at regional zoom they read alike | Medium | Make the selection a cell-sized square outline (the analysis unit is a 2 km cell) or a crosshair, not a ring. Keep the pink ring for IOCG deposits | Selection and deposits are never confused |
| 15 | Idle inspector is empty space | `ExplainPanel.tsx` idle state | O: 352 px with three lines of help | Medium | Idle content: "How to read this map" (3 bullets), a link to the targets, and the region's confidence mix from `/meta` | A learns the model in 10 seconds |
| 16 | Target filter form is cramped | `TargetList.tsx`, `.target-form` | O: "Min. km from known" wraps onto 3 lines in the 248 px rail; the explanatory text sits under the form | Low | Collapse filters into "Filters (10 targets, ≥10 km from known deposits)". Labels on one line: "Number of targets", "Minimum distance from known deposits (km)" | Cleaner list; same controls |
| 17 | Technical header tag | `App.tsx` header | O: "Primary score: label-free baseline" | Low | Keep the "Relative ranking, not probability" tag permanently. Replace the other with "Model: geological baseline", with a tooltip saying it uses no deposit labels | A understands; C still sees it |
| 18 | Analyst metadata uses code styling | `AskPanel.tsx` | O: provider shown in `code` in the panel header and again in every answer badge | Low | One header line "Answers by: Groq (openai/gpt-oss-20b) · checked against tool data". Keep badges for grounded/ungrounded, fallback and policy guard only | Calmer chat; every guard indicator kept |
| 19 | No validation view | (none) | O: `/meta` validation is never shown; C must open REPORT.md | Medium | Read-only "Model & validation" view from `/meta` (see §4) | C can check the model inside the app |
| 20 | Small screens put targets last | `styles.css` media query ≤1000 px | I (CSS only): order is map, inspector, rail, so targets come after the explanation | Medium | Order: map, targets, inspector | Mobile users reach "where next" first |
| 21 | Verbose live region | `ExplainPanel.tsx` `aria-live="polite"` on the whole section | I: a screen reader may read the full explanation after every click | Low–Med | Put `aria-live` on a short status line only ("Explanation loaded: score 76.0, p96, low confidence") | Short, useful announcements |
| 22 | Keyboard "explain centre" is invisible | `MapView.tsx` | O: Enter explains the map centre, but nothing marks the centre | Low | Show a small crosshair while the map has keyboard focus | Discoverable keyboard path |
| 23 | Target markers cluster near Tennant Creek | `MapView.tsx` | O: targets 1, 2, 5 and 7 overlap pink deposit rings at regional zoom | Low | Raise target markers above deposits (already DOM) and add a subtle white halo; clustering not needed for 10 markers | Legible numbers |

Positive findings to keep:
- WAI-ARIA tabs with stable panels.
- A stale-response-safe selection reducer.
- A safe answer renderer.
- The grounded and UNGROUNDED, fallback and policy-guard indicators.
- Citations that fly the map, with focus moving to "Back to answer".
- The colour-blind-safe viridis ramp and Okabe-Ito accents.
- The legend never hides coverage keys.
- Explicit labels "comparison only" and "experimental".
- Plain HTTP-error messages.

---

## 4. Proposed information architecture

The workflow maps onto the existing structure. No new routes.

```
Header:  GeoMine · Tennant Creek – Mount Isa · [Relative ranking, not probability] · [Model: geological baseline ⓘ]
┌ Left rail (collapsible) ┐┌──────────── Map (primary) ────────────┐┌ Inspector ─────────────────────────────┐
│ Tabs: Targets | Layers  ││ score raster + deposits + targets      ││ Tabs: Location | Ask | Model          │
│                         ││ compact legend (always visible)        ││  Location = overview › evidence ›     │
│                         ││                                        ││             technical details         │
└─────────────────────────┘└────────────────────────────────────────┘└───────────────────────────────────────┘
Footer: attribution (unchanged)
```

Primary workflows:
1. **Where next?** Targets list, then click a card. The map flies there and the inspector shows the Location overview.
2. **Why here?** The Location overview gives the score, ranking, reliability and three plain drivers. "Inspect evidence" adds components, points lost, coverage and distances.
3. **How far can I trust it?** The reliability block sits in the overview and is never collapsed when confidence is not high. The confidence overlay is in Layers. The Model tab has validation and the GA comparison.
4. **Can I just ask?** The Ask tab offers suggested questions grouped by intent. "This cell" follows the selection, and citations fly the map (unchanged behaviour).

**Why tabs and not a dockable or floating analyst panel?**
- The Ask panel already keeps its state across tab switches.
- A floating dock would cover the map and needs drag, resize and z-order logic.
- On narrow screens a dock becomes a second overlay.

**Why "Model" as a third inspector tab and not a separate page?** It is read-only reference material that C consults beside the map. A page would add routing and lose the map context.

---

## 5. Basic versus advanced information matrix

Levels:
- **L1 Default**: always visible.
- **L2 Detail**: one click ("Inspect evidence", opened automatically for medium and low confidence).
- **L3 Advanced**: "Technical details" `<details>`, the Model tab, or the "Model comparison (experimental)" group.

| Existing feature or information | Current location | Default (L1) | Detail (L2) | Advanced (L3) | Proposed placement |
|---|---|---|---|---|---|
| Prospectivity map (baseline score) | Map, main layer | ✔ | | | Map (unchanged) |
| Colour ramp and "relative ranking, not probability" | Legend, header tag, Explain | ✔ | | | Compact legend, header tag, Location overview |
| Layer description ("p50=19.2 … p99=98.4") | Legend body | | ✔ | | Legend "About this layer" |
| Known IOCG and other deposits | Map and legend | ✔ | | | Unchanged symbols; legend keys |
| Ranked targets (rank, score, percentile, confidence) | Targets tab | ✔ | | | Target cards |
| Target coordinates, distance from known | Target cards | ✔ (distance) | ✔ (coordinates) | | Card line 2: "11 km from known deposits"; coordinates in the overview |
| Target reason | Target cards (codes) | ✔ (plain driver) | | codes | Card line 3 = `top_drivers[0]` text; codes in `title` |
| Tie note | — (missing) | ✔ | | | Above the list when ties exist |
| Target filters (count, min km) | Targets tab, always open | | ✔ | | "Filters" disclosure with a summary in its label |
| Selected cell score, percentile, ruler | Explain | ✔ | | | Location overview |
| Confidence badge | Explain | ✔ | | | Overview, next to the score |
| Coverage reasons | Explain, below the fold | ✔ if medium/low | ✔ if high ("No reliability flags") | | Overview reliability block |
| Missing and thin layer codes | Explain | | ✔ | | Evidence block, secondary text |
| Distance to nearest known IOCG deposit | — (in the API, not shown) | ✔ | | | Overview line |
| Top 3 drivers | Explain | ✔ (text) | ✔ (with points) | | Overview list; points shown in L2 |
| Component bars | Explain | ✔ (bars and evidence words) | ✔ (0–1 value, points lost) | | Overview bars; L2 table |
| Score identity / floor formula | Explain | | | ✔ | Technical details |
| Exact layer points (`layer_points`) | — | | | ✔ | Technical details table |
| GA reference (both assessments) | Explain | | | ✔ | Technical details, plus the Model tab comparison |
| Model A / B / PU bagging percentiles, refit spread, PU disagreement, PU drivers, ML note | Explain `<details>` | | | ✔ | Technical details › "Comparison models" |
| Model version | Explain | | | ✔ | Technical details; the Model tab lists all versions from `/health` |
| Cell ID, coordinates | Explain top line | | ✔ | | Overview subtitle (coordinates), cell ID in L2 |
| Map main layer: score | Layers | ✔ | | | Layers › Prospectivity |
| Component layers (4) | Layers | | ✔ | | Layers › Mineral-system components |
| Model A, Model B, PU bagging layers | Layers | | | ✔ | Layers › "Model comparison (experimental)" |
| Overlays: coverage/confidence | Layers | ✔ (toggle) | | | Layers › Reliability (first overlay) |
| Overlays: uncertainty, PU disagreement | Layers | | | ✔ | Layers › Reliability › more |
| Opacity | Layers (overlays only) | ✔ | | | "Map layer opacity" and "Overlay opacity" |
| Analyst: ask, conversation, new conversation | Ask tab | ✔ | | | Ask tab (unchanged) |
| Analyst: suggested questions (10) | Ask chips (Q1–Q10) | ✔ (plain labels) | | ✔ (Q ids in `title`) | Grouped chips |
| Analyst: grounded/UNGROUNDED, fallback, policy guard, rewritten note | Answer badges | ✔ | | | Unchanged, always visible |
| Analyst: provider and model | Header and each answer | ✔ (once) | | | Ask header line |
| Analyst: unsupported numbers and wording violations | Answer | ✔ (when ungrounded) | | | Unchanged |
| Analyst: tool trace, rejected attempts | `<details>` | | | ✔ | Unchanged |
| Analyst: cited locations | Answer | ✔ | | | Unchanged |
| Validation metrics (AUC, capture @5/10/20, CIs, n deposits) | — (only via analyst Q3 and REPORT.md) | | | ✔ | Model tab (from `/meta`) |
| Model selection decision and failed checks | — | | | ✔ | Model tab |
| Region confidence mix | — | ✔ (idle state) | | ✔ | Idle Location view, Model tab |
| Success-rate curves, ablations | REPORT.md only | | | (not available) | Not in the UI without an API change; the Model tab notes "see REPORT.md" |
| Basemap error and startup error banners | Banner | ✔ | | | Unchanged |
| Attribution and citations | Footer | ✔ | | | Unchanged |

Nothing user-facing is removed. Every item either keeps its place or moves to a labelled disclosure.

---

## 6. Design alternatives

### A. Refine in place with contextual disclosure (recommended)

- **Layout:** the current three columns. The inspector gains a third tab, "Model". The explanation is split into Overview, "Inspect evidence" and "Technical details". The layer list is grouped.
- **Workflow:** unchanged. Targets or a click lead to Location; then Ask and Model.
- **Advantages:**
  - Smallest diff and no new state library.
  - Every existing test keeps its meaning.
  - Native `<details>` is accessible and needs no code.
  - Trust information stays in the default view.
- **Disadvantages:**
  - Still three columns on mid-size laptops.
  - The inspector stays 352 px wide.
- **Complexity:** low.
- **Effort:** about 2.5–3.5 days for P0 and P1.
- **Risks:**
  - Tests that check text in collapsed sections must be updated: content inside closed `<details>` is still in the DOM but not visible.
  - Copy errors could change scientific meaning, mitigated by using API strings verbatim.

### B. Map-first with a single contextual drawer and a docked analyst

- **Layout:**
  - The left rail becomes a slide-over drawer (targets and layers).
  - The right inspector opens only when a location is selected.
  - The analyst becomes a bottom dock that can expand.
- **Workflow:** the map fills the screen. Selecting a location opens the drawer; the analyst is summoned.
- **Advantages:** maximum map area; looks like professional GIS tools.
- **Disadvantages:**
  - More layout states (drawer open or closed, dock height).
  - Focus management for overlays.
  - The dock covers map content.
  - Citations need extra choreography.
  - The empty-inspector issue is replaced by discoverability issues.
- **Complexity:** medium.
- **Effort:** about 5–7 days.
- **Risks:**
  - Regressions in keyboard flow and focus return.
  - Map resize events (MapLibre needs `resize()` when containers change).
  - Rewriting `App.test.tsx`.

### C. Two workspaces: "Explore" and "Science"

- **Layout:** a top-level switch. Explore is A's simplified view. Science is a dense workspace with the comparison layers, the validation table, GA side-by-side and the technical attributions.
- **Workflow:** most users stay in Explore; reviewers switch.
- **Advantages:** very clean default; room for future scientific views.
- **Disadvantages:**
  - Duplicated map state, or a shared map with two control sets.
  - Mode errors: "why can't I see Model B?"
  - Risk of hiding warnings in one mode.
  - The most code.
- **Complexity:** high.
- **Effort:** about 7–10 days.
- **Risks:**
  - Submission delay.
  - Two layouts to test.
  - Splitting reliability information across modes conflicts with "never hide coverage" (CLAUDE.md §10).

### Global Basic/Advanced toggle compared with contextual disclosure

| | Global toggle | Contextual `<details>` (recommended) |
|---|---|---|
| State | New app-wide flag, passed through or stored in context | None: native element state |
| Risk of hiding warnings | High, if a warning lands in "Advanced" | Low: reliability is never inside a closed disclosure when confidence is not high |
| Discoverability | Users may never find the switch | Every section labels what it holds |
| Tests | Every component gains two render paths | One render path |

**Recommendation: A.** It fixes every High issue with the smallest regression surface. It also keeps the stable components the 43 tests cover, and it fits the submission stage. A later "Expand all technical details" button (P2) can give C a one-click way to open everything without a global mode.

---

## 7. Wireframes (low fidelity, ASCII)

Widths match the current grid: rail 248 px, inspector 352 px.

### 7.1 Initial application load
```
┌ GeoMine · IOCG prospectivity, Tennant Creek – Mount Isa      [Relative ranking, not probability] [Model: geological baseline ⓘ] ┐
├ Targets | Layers ‹ ┬──────────────────────────────────────────────────┬ Location | Ask | Model ─────────┤
│ ▒▒▒▒▒▒▒▒▒▒▒▒▒▒     │                                                  │ ▒▒▒▒▒▒▒▒▒▒▒▒▒▒▒▒▒                │
│ ▒▒▒▒▒▒▒▒▒          │            Loading map layers…                   │                                  │
│ ▒▒▒▒▒▒▒▒▒▒▒▒       │                                                  │                                  │
├────────────────────┴──────────────────────────────────────────────────┴──────────────────────────────────┤
│ Contains data from Geoscience Australia, licensed under CC BY 4.0. Murr et al. (2019); Huston et al. …     │
```

### 7.2 Map exploration, nothing selected
```
├ Targets | Layers ‹ ┬──────────────────────────────────────────────────┬ Location | Ask | Model ─────────┤
│ Filters: 10 targets,│ ┌ Legend ───────────┐                    [+][-]   │ How to read this map             │
│ ≥10 km from known ▸ │ │ Prospectivity     │                             │ • Colour = regional ranking of    │
│ Targets 1–5 share   │ │ ▁▂▃▄▅▆▇ 0 → 100   │     (score raster at 80 %   │   mineral-system evidence.        │
│ the top score 100.0.│ │ Relative ranking, │      opacity, OSM labels    │ • Not a probability of a deposit. │
│ Order within ties ⓘ │ │ not probability   │      readable)              │ • Click a cell or a target to see │
│ ① 100.0 · top 1 %   │ │ ◯ IOCG  ∘ other   │                             │   why it scores as it does.       │
│   ● high · 11 km    │ │ ① target          │                             │ Region: 16 % high, 48 % medium,   │
│   Crustal domain    │ │ About this layer ▸│                             │ 36 % low confidence cells         │
│   boundary (pathway)│ └───────────────────┘                             │ [Show top target]                 │
│ ② 100.0 · top 1 % … │                                 100 km ⎯⎯       │                                  │
```

### 7.3 Selected exploration target (rail)
```
│ ▌① 100.0  top 1 %   ● high          │  ← selected: accent bar + wash, aria-current
│ ▌  11 km from known deposits         │
│ ▌  Within 75 km of a crustal domain  │  ← API top_drivers[0] text without the points prefix
│ ▌  boundary, hanging-wall side       │
│ ▌  (pathway)                         │
│  ② 100.0  top 1 %   ● high  …        │
Map: the selected cell is drawn as a 2 km square outline, not a ring; the target number stays on top.
```

### 7.4 Simplified location explanation (L1)
```
┌ Location ───────────────────────────────────────┐
│ 19.812°S, 138.607°E                             │
│ 76.0  score     p96  regional percentile        │
│ ▕▁▂▃▄▅▆▇▇▇▇▇▇▇▇▇▇▇▇▇▇▇▇▇▇▇▇▇▇▇▇▇▇▇▇┃▏ p50 p80 p90 │
│ Relative ranking, not probability.              │
│ ┌ ⚠ Low confidence ───────────────────────────┐ │  ← never collapsed when not high
│ │ • Score relies mainly on coarse geophysics   │ │
│ │ • 165 km from the nearest known IOCG cell:   │ │
│ │   outside the validated districts            │ │
│ │ • Data-driven comparison is unstable here    │ │
│ └──────────────────────────────────────────────┘ │
│ Why it scores high                               │
│ 1. Crustal conductors above Moho to 15 km (pathway) │
│ 2. Mantle conductors 100 km to Moho (source)     │
│ 3. Magnetite-rich rocks from inversion (deposition)│
│ Evidence  Source ████████ strong                 │
│           Energy ████░░░░ moderate               │
│           Pathway ███████ strong                 │
│           Deposition ██████░ moderate            │
│ ▸ Inspect evidence   ▸ Technical details         │
└──────────────────────────────────────────────────┘
```
Reason and driver texts come from the API. Where shortening is shown (for example "Data-driven comparison is unstable here"), the implementation must use the API sentence verbatim or drop that wording. The plan does not invent text.

The "strong / moderate / weak" words need fixed thresholds. They are a presentation mapping of the 0–1 component value and must be documented and tested. If they are not approved, show only the bar and the value.

### 7.5 Detailed geological inspection (L2, "Inspect evidence" open)
```
│ ▾ Inspect evidence                               │
│   Component    Evidence (0–1)   Points lost      │
│   Source           1.00             0            │
│   Energy           0.46          17.1            │
│   Pathway          1.00             0            │
│   Deposition       0.73           6.9            │
│   Drivers with points                            │
│   +19.9  P4  crustal conductors … [AusLAMP]      │
│   +19.9  S6  mantle conductors … [AusLAMP]       │
│   +18.6  T1b2 magnetite-rich rocks … [inversions]│
│   Missing layers: none · Thin layers: S6, D3, P4 │
│   Nearest known IOCG deposit: 165 km             │
│   Cell c_319_304                                 │
```

### 7.6 Advanced settings (Layers tab)
```
│ Map layer                                        │
│ (•) Prospectivity score                          │
│ ▸ Mineral-system components (4)                  │
│ ▾ Model comparison (experimental)                │
│   Not the served score; for comparison only.     │
│   ( ) Model A   ( ) Model B   ( ) PU bagging     │
│ Map layer opacity  ───────●──  80 %              │
│ Reliability overlays                             │
│ [ ] Coverage / confidence                        │
│ ▸ More: uncertainty (refit spread),              │
│         PU bagging disagreement (not calibrated) │
│ Overlay opacity    ─────●────  70 %              │
```

### 7.7 Model comparison (Model tab, top)
```
┌ Model ──────────────────────────────────────────┐
│ Served score: geological baseline (no deposit   │
│ labels used). Comparison models are shown for   │
│ transparency only.                              │
│ Model        Selected?  Why not                 │
│ Model B      no         no exact layer-level    │
│                         attribution             │
│ Model A      no         gain, CI and worst-fold │
│                         checks failed           │
│ PU bagging   no         gain, CI and worst-fold │
│                         checks failed           │
│ Versions: baseline-363212d8, modelA-…, …        │
└──────────────────────────────────────────────────┘
```
The failed-check names come from `/meta.validation.selection.candidates[*].failed_checks`. Mapping them to words is a fixed lookup of check names, not new results.

### 7.8 Scientific validation (Model tab, continued)
```
│ Spatial block CV · 5 folds · 50 km blocks · 10 km buffer         │
│ 28 deposits in 25 cells tested                                   │
│ Primary metric: capture rate at 10 % of area (AUC is biased:     │
│ unlabelled cells are not negatives)                              │
│ Method        Capture@10   95 % CI       AUC    95 % CI          │
│ Baseline      0.72         [0.41, 0.91]  0.904  [0.80, 0.96]     │
│ Model A       0.80         [0.52, 1.00]  0.826  [0.58, 0.98]     │
│ …all rows returned by /meta: model_B, model_PUBAG,               │
│ GA_comprehensive, GA_coverage (GA rows labelled "built knowing   │
│ deposit locations: optimistic reference")                        │
│ ▸ Capture @5 / @20, mean and worst-fold AUC                      │
│ Success-rate curves and ablations: see REPORT.md (not served     │
│ by the API).                                                     │
```
Every number is rendered from `/meta`; nothing is typed into the UI.

### 7.9 AI analyst interaction
```
┌ Ask ────────────────────────────────────────────┐
│ Answers by Groq (openai/gpt-oss-20b) · every     │
│ number checked against GeoMine data              │
│ "This cell" = 19.812°S, 138.607°E               │
│ Suggested questions                              │
│ About a place:  [Score near Cloncurry]           │
│   [Top layer at Tennant Creek] [E Tennant vs Mt Isa]│
│ About the model: [How well does it find deposits?]│
│   [5 targets ≥10 km from known]                  │
│ About this cell: [Is this score reliable?]       │
│   [Why differ from GA?] [Drill holes here?]      │
│ Limits: [Copper price] [Probability request]     │
│ ┌──────────────────────────────────────┐ [Ask]   │
│ └──────────────────────────────────────┘         │
│ You: Is this high score reliable?                │
│ [grounded] [fallback used] [policy guard]        │  ← unchanged indicators
│ <answer text>                                    │
│ Cited locations: ▸ c_319_304 19.812°S…           │
│ ▸ Tool trace (3), 14 numbers checked             │
└──────────────────────────────────────────────────┘
```

### 7.10 Loading, empty and error states
```
Loading target list:  ▒▒▒▒▒▒▒▒▒ ×3 (skeleton, aria-busy)            ← unchanged
Loading explanation:  ▒▒▒▒ block + 2 lines (aria-busy)               ← unchanged
Empty targets:        "No target matches these filters. Try a smaller distance from known deposits."
Outside grid (404):   "No data here: this point is outside the 2 km grid (GA data footprint)."  ← existing copy
API down (startup):   red banner "The API is unreachable. Is `docker compose up` running?"      ← existing copy
Artefacts missing:    banner "Model artefacts are not available: run step 1 …"                 ← existing copy
Basemap offline:      amber banner (unchanged); overlays keep working
Analyst error:        inline alert in the turn; earlier turns kept                              ← unchanged
Model tab, /meta fails: "Validation summary unavailable (API error …). The map and explanations still work."
```

---

## 8. Proposed component architecture

```
App                                   (edit: third inspector tab, opacity state for the main layer, meta fetch)
├─ Header                             (unchanged markup in App; copy edit of one tag)
├─ rail Tabs
│   ├─ TargetList                     (refactor: tie note, plain driver line, Filters disclosure)
│   └─ LayerControls                  (refactor: grouped fieldsets, two opacity sliders)
├─ MapView                            (small edit: main-layer opacity prop, selected-cell square, keyboard crosshair)
├─ Legend                             (refactor: compact default, "About this layer" disclosure)
├─ inspector Tabs
│   ├─ LocationPanel  ← rename/split of ExplainPanel
│   │   ├─ LocationOverview           (new, small: score, ruler, ReliabilityBlock, drivers, evidence bars)
│   │   ├─ ReliabilityBlock           (new, small: badge plus reasons; open unless confidence is high)
│   │   ├─ EvidenceDetails            (moved code: component table, drivers with points, coverage codes, distances)
│   │   └─ TechnicalDetails           (moved code: formula, layer_points, GA reference, ML comparison, model version)
│   ├─ AskPanel                       (edit: grouped presets, single provider line; Result unchanged)
│   └─ ModelPanel                     (new: reads /meta, renders validation and selection tables)
└─ Footer                             (unchanged)
lib/format.ts   (add: fmtKm, evidenceWord thresholds, stripPoints for driver text)
api/client.ts   (add: getMeta; the endpoint and type already exist in schema.d.ts)
state/selection.ts (unchanged)   Tabs.tsx (unchanged)   lib/answer.tsx (unchanged)   lib/legend.ts (unchanged)
```

- **Unchanged:** `Tabs`, `selectionReducer`, `AnswerText`, `parseLegend`/`gradientCss`, `Footer`, `errorMessage`, `api/client.ts` except one added function.
- **Split:** `ExplainPanel` (207 lines) becomes four small components in `components/location/`. The `ExplainPanel` export can stay as an alias, keeping imports and tests stable during the change.
- **Genuinely new:** `ModelPanel` (L3 validation) and `ReliabilityBlock` (shared by the overview and, later, possibly target cards).
- **No new dependencies.** Tables are plain HTML and disclosures are native `<details>`. No charting library: the curves are not served by the API.

---

## 9. Implementation plan

Each phase is one reviewable PR. Effort assumes one engineer who knows the codebase.

### Phase 0 — honesty and readability fixes (P0, ~0.5 day)
- **Files:** `TargetList.tsx`, `MapView.tsx`, `LayerControls.tsx`, `App.tsx`, `styles.css`, `lib/format.ts`, `AskPanel.tsx`, tests.
- **Changes:**
  - Tie note from `targets.ranking`.
  - Target line 3 uses `top_drivers[0]` without its points prefix.
  - Main-layer opacity (default 0.8) plus a relabelled overlay slider.
  - `.badge.low` contrast fix.
  - Base font 14 px.
  - Plain chip labels with the `Qn` id kept in `title` and `data-qid`.
- **Dependencies:** none. `TargetsResponse.ranking` and `Target.top_drivers` are already typed.
- **Risks:**
  - The driver-prefix stripping regex must fall back to the full string if the format changes.
  - Chip-label tests need updating.
- **Tests:**
  - Tie note appears only when ≥2 targets share a score.
  - The plain driver is shown, and falls back to `reason` when `top_drivers` is empty.
  - The opacity prop reaches `setPaintProperty` on the base layer (mock map).
  - Chips still number 10 and still send the exact preset question text.
- **Acceptance:**
  - Place names are readable at zoom 9 over the default score layer (browser check).
  - No target card shows a bare code list.
  - All 43 existing tests are updated or still pass; `tsc` and ESLint are clean.

### Phase 1 — Location panel with progressive disclosure (P0, ~1 day)
- **Files:** `components/ExplainPanel.tsx`, which becomes `components/location/*`; `styles.css`; `components.test.tsx`.
- **Changes:**
  - Overview with the ReliabilityBlock directly under the score: reasons visible when confidence is medium or low, and "No reliability flags for this cell" when high.
  - Plain drivers.
  - Evidence bars.
  - "Inspect evidence" with the headed component table, drivers with points, coverage codes, distances and cell ID.
  - "Technical details" with the formula, `layer_points`, GA reference, comparison models and model version.
  - The "map shows Model X" note stays in the overview whenever the main layer is not the score.
- **Risks:**
  - Tests using `getByText` still pass on closed `<details>` because the content stays in the DOM.
  - Visibility assertions must use `toBeVisible`.
  - Copy must reuse API strings.
- **Tests:**
  - For the `c_319_304`-like fixture (low confidence), the reasons are visible without opening anything.
  - Component values and points sit in separate labelled columns, and 0 prints as "0".
  - GA reference and model version are present inside "Technical details".
  - The ranking note is always present.
- **Acceptance:**
  - At 1568 × 750, score, percentile, reliability and three drivers are visible without scrolling for both fixture cells.
  - Every field shown before the change is still reachable.

### Phase 2 — layers, legend, idle state, selection marker (P1, ~0.75 day)
- **Files:** `LayerControls.tsx`, `Legend.tsx`, `MapView.tsx`, `ExplainPanel` idle state (now in `location/`), `App.tsx` (fetch `/meta` for confidence counts), `styles.css`.
- **Changes:**
  - Grouped layer list with experimental models in `<details>`.
  - Compact legend; coverage keys still always visible.
  - Idle "How to read this map".
  - Square cell outline for the selection.
  - Keyboard crosshair.
  - Small-screen order: map, targets, inspector.
- **Risks:**
  - MapLibre layer ordering when overlays move (keep the existing `moveLayer(name, "deposits-other")`).
  - Legend collapse test expectations.
- **Tests:**
  - Selecting a model in the collapsed group still sets the base layer.
  - Legend collapsed still shows the ranking note and active overlay keys (existing test kept).
  - The idle state renders the confidence mix from a `/meta` fixture and degrades gracefully when `/meta` fails.

### Phase 3 — Model & validation tab (P1, ~1 day)
- **Files:** `api/client.ts` (`getMeta`), new `components/ModelPanel.tsx`, `App.tsx`, a new fixture `test/fixtures/meta.json` captured from the live API, tests.
- **Changes:**
  - Validation table from `/meta.validation.metrics`: capture@10 with CI and AUC with CI first; other columns in a disclosure.
  - Method line and `n_deposits_tested`.
  - Selection table from `selection.candidates`.
  - Model versions from `/health`.
  - Pointer to REPORT.md for curves and ablations.
- **Dependencies:** none on the backend. `/meta` and its schema exist.
- **Risks:**
  - If the `metrics` row shape is loosely typed (it is a list of dicts), render known keys defensively and skip unknown ones. Never compute new metrics in the UI.
- **Tests:**
  - Renders every method row present in the fixture.
  - Shows the number of deposits tested.
  - Error state when `/meta` fails.
  - No number appears that is not in the fixture (snapshot of the rendered numbers against the fixture values).

### Phase 4 — deferred (P2)
- "Expand all technical details" button.
- Criterion display names for codes (needs a new API field, for example a `layers` catalogue on `/meta`; separate approval, backend change).
- Success-rate curve data endpoint and a small SVG chart (backend change).
- Target-card reliability tooltip.
- Full responsive and mobile pass.
- Label-only basemap tiles (a new external tile service needs a licence and offline review).

**Minimum viable redesign: Phases 0 and 1 (about 1.5 days).** They resolve all six High issues. Phases 2–3 (about 1.75 days) are worth doing if time allows. Phase 4 is post-submission.

---

## 10. Testing and acceptance criteria

| Area | How it is verified |
|---|---|
| Map functionality | Existing `App.test.tsx` flows (load, pick, target select, citation fly-to). Manual browser pass: pan, zoom, click, Enter on the map, layers render at zoom 6, 9 and 11 |
| Target filtering | Existing filter test; new tie-note and plain-driver tests; manual check that `n` and `min_km` still drive `/targets` |
| Location selection | `selectionReducer` tests (unchanged); stale response still ignored; selection marker drawn |
| Layer switching | Existing base and overlay test, extended for grouped fieldsets and main-layer opacity |
| Explanation correctness | Fixture-driven tests: every displayed number equals the fixture value; component score and points in separate labelled columns; drivers are the API strings (no rewritten wording) |
| Information visibility | Tests assert that the ranking note, confidence badge and (for medium and low confidence) reasons are visible without interaction; technical items are present in the DOM inside `<details>` |
| AI analyst | Existing AskPanel tests kept: grounded and UNGROUNDED badges, fallback notice, policy guard, history ≤6, citations, error. Chip test updated to plain labels and still 10 presets with exact question text |
| API compatibility | `npm run gen:api` produces no diff; `client.ts` adds only `getMeta`; backend tests untouched |
| Scientific information preserved | Checklist from §5: every row reachable in the UI after the change (manual sign-off) |
| Accessibility | Keyboard-only pass (tab order rail, map, inspector; arrow keys in tabs; Enter on map; focus to "Back to answer"). Contrast measured in Chrome DevTools for every badge and text token. Screen-reader smoke test (NVDA) of the live-region line. No compliance claim without these runs |
| Responsive | Manual at 1280 × 800, 1440 × 900, 1568 × 750 and ≤1000 px width; the order map, targets, inspector at small widths |
| Regression suite | `npm run test`, `npm run typecheck`, `npm run lint` all green; frontend Docker image builds; `docker compose up` smoke test |

---

## 11. Risks and trade-offs

| Risk | Likelihood | Mitigation |
|---|---|---|
| A reliability warning ends up inside a closed section | Medium | ReliabilityBlock is outside every disclosure and auto-shows reasons for medium and low confidence; a test enforces it |
| Rewritten copy changes scientific meaning | Medium | Use API strings verbatim (drivers, reasons, interpretation, notes); new UI copy limited to labels and headings, reviewed against CLAUDE.md rule 8 |
| "Strong / moderate / weak" words imply calibration | Low–Med | Optional; fixed documented thresholds on the 0–1 component value, or omit and show the value |
| Main-layer opacity misread as a data change | Low | Default 0.8 keeps the ramp legible; the legend ramp is unchanged |
| Frontend complexity grows | Low | No new libraries or global state; split components are smaller than today's `ExplainPanel` |
| `/meta` loosely typed metric rows | Low | Defensive rendering of known keys only; never compute in the UI |
| Map rendering issues when layouts change | Low | Grid columns unchanged; MapLibre already handles container size; check after legend move |
| Test churn delays submission | Medium | Phase 0–1 only for the minimum; every phase is one PR and the app stays shippable between phases |
| API limits (no criterion names, no curves) | Certain | Deferred to P2 with backend approval; the UI points to REPORT.md instead of inventing content |

---

## 12. Final recommendation

**Implement now (Phases 0 and 1, about 1.5 days):**
- Tie note.
- Plain-language target reasons.
- Main-layer opacity.
- Low-badge contrast.
- 14 px base type.
- Plain analyst presets.
- The Location panel split into Overview, "Inspect evidence" and "Technical details", with the reliability block always above the fold.

**Implement if time allows (Phases 2 and 3, about 1.75 days):**
- Grouped layers.
- Compact legend.
- Idle "how to read" state.
- Square selection outline.
- Small-screen order.
- The read-only Model & validation tab from `/meta`.

**Keep unchanged:**
- The three-column layout and map-first grid.
- The `Tabs` component.
- The selection reducer.
- The API client and contract.
- The safe answer renderer.
- Every analyst guard indicator.
- Colour ramps and layer data.
- The legend's always-visible coverage keys.
- The footer attribution.
- Everything outside `frontend/`.

**Defer (needs backend work or post-submission):**
- Criterion display names.
- Success-rate curve endpoint and chart.
- Ablations in the UI.
- Label-only basemap.
- A full mobile pass.
- An "expand all" control.

**UI/UX AUDIT COMPLETED — IMPLEMENTATION AWAITING APPROVAL**
