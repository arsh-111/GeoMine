# Phase 5 summary — Map UI & layer overlays

Branch `phase5-map-ui` (from `phase4-explanations-api`). Status words follow CLAUDE.md rule 10.

## What was built (implemented, executed)

| Part | Detail |
|---|---|
| Driver wording | `configs/features.yaml` notes for S3, D1, D2, P2 and T1 sub-classes rewritten from GA's *IOCG Assessment Criteria Table* wording; explanations + layers regenerated (`run_all --only explanations layers`). Guard: `tests/test_layer_audit.py::test_feature_notes_are_specific`. |
| API contract | `scripts/export_openapi.py` writes `frontend/openapi.json`; `tests/test_openapi_snapshot.py` fails on drift. `npm run gen:api` → `frontend/src/api/schema.d.ts` (openapi-typescript). |
| UI | React 19 + TypeScript 5.9 + Vite 8 + MapLibre GL 6. Components: `MapView`, `LayerControls`, `Legend`, `TargetList`, `ExplainPanel`, `AskPanel` (Phase 6 placeholder, shows provider from `/health`), `Footer`. All data via `src/api/client.ts` (`/api` prefix); ESLint forbids raw `fetch` elsewhere. |
| Map | OSM standard raster tiles (attribution shown) over a plain background; overlays are MapLibre image sources from `/layers/{name}.png` + bounds with `raster-resampling: nearest`; deposits GeoJSON (strict IOCG = pink ring, other = white dot); numbered target markers are focusable buttons; URL hash `#zoom/lat/lon` for shareable views. |
| States | Loading skeletons (targets, explanation, layers); errors: 404 → "outside the 2 km grid", 422 lat/lon → "outside the study area", 503 → "run step 1", network → "API unreachable"; basemap tile failure → banner, everything else keeps working. Stale explain responses are dropped (request-id reducer). |
| Accessibility | Radio/checkbox layer controls with labels; target list items are buttons with ARIA labels and `aria-current`; explanation panel `aria-live="polite"`; component bars are `role="meter"`; map has `role="application"`, keyboard pan/zoom and **Enter explains the cell at the map centre**; visible focus ring; colour-blind-safe palettes (viridis; Okabe–Ito for confidence and components). |
| Docker | `frontend/Dockerfile`: `node:24-alpine` build stage runs `npm ci`, typecheck, lint, test, build (image only builds if all pass); `nginx:1.29-alpine` serves `dist/`, SPA fallback, proxies `/api/` → `http://api:8000/`. `docker-compose.yml` `frontend` service on `${UI_PORT:-8080}`, `depends_on: api (service_healthy)`. `UI_PORT` added to `.env.example`. |

## Checks executed (actual outcomes)

| Check | Result |
|---|---|
| `npm run typecheck` | passed (0 errors) |
| `npm run lint` | passed (0 problems) |
| `npm test` (Vitest + Testing Library, fixtures captured from the real API) | **26 passed / 26** (5 files) |
| `npm run build` | passed |
| `docker compose up -d --build` (API + frontend) | both images built; `api` healthy; `frontend` served on 8081 for this check (host port 8080 was already held by an unrelated container — not touched; `UI_PORT=8081`) |
| Through nginx: `/`, `/api/health`, `/api/layers/score.png` | 200 / `{"status":"ok",...,"llm_provider":"deterministic"}` / `image/png` |
| Python suite (Docker `geomine-pipeline`): `pytest -q` | **115 passed** |
| `ruff check src scripts tests` | passed |

## Browser verification (headless Chrome 1500×950 via DevTools protocol, real time)

The Claude-in-Chrome extension was not connected, so the interactive check used local headless Chrome
(SwiftShader WebGL) driven over the DevTools protocol; screenshots in `reports/figures/phase5/`.

| Check | Outcome |
|---|---|
| Overlay sharpness at zoom 6 / 9 / 11 | 2 km cells render as crisp blocks at zoom 9 and 11, no blending (`ui_zoom11_sharpness.png`). **PNG + bounds is sufficient; XYZ tiles not needed.** |
| Click Cloncurry (−20.70, 140.50) | panel: cell `c_374_399`, score 44.4, p91, high confidence, 4 bars, 3 drivers, GA 0.171 / 0.548, model `baseline-363212d8` (`ui_zoom9_cloncurry_explain.png`) |
| Select target 1 in list | map flew to zoom 9 at −19.558, 134.248; panel explained `c_297_77` (score 100.0, p100); deposition layer radio switched the raster (`ui_target1_flyto_deposition.png`) |
| Click outside study area | "No data here: this point is outside the study area …" |
| OSM tiles blocked | warning banner; overlays, deposits, targets, explanation, confidence overlay + legend all work (`ui_offline_confidence_overlay.png`) |
| Console errors after fixes | none |

### Bugs found by the browser check and fixed

1. **Deposits never rendered in the production build** — console: `Worker failed to load`. MapLibre 6 locates its
   worker relative to its own module URL, which bundling breaks. Fix: import the worker as a hashed asset
   (`maplibre-gl-worker.mjs?url`) and call `setWorkerUrl`. Unit tests could not catch this (MapLibre is stubbed in jsdom).
2. **nginx served `.mjs` as `application/octet-stream`** (module workers need a JS MIME type) — added a `\.mjs$`
   location with `application/javascript`.
3. **Clicks outside the study-area box showed raw Pydantic JSON** (422) — now a plain "outside the study area"
   message; unit-tested.

## Known issues / limitations

- Top targets cluster around Tennant Creek (driven by T1a magnetite-rich proxies); 20 km spacing is enforced but the
  list is not regionally balanced (Phase 4 note, unchanged).
- Offshore polygon is approximate (Phase 4 decision).
- Main bundle ~1.3 MB minified (MapLibre); acceptable for a local prototype, chunk warning limit raised with a comment.
- Mobile layout is a basic single-column stack; full mobile polish is STRETCH.
- Interactive verification ran in headless Chrome, not the user's own Chrome session.
- `AskPanel` is disabled until Phase 6 (`POST /ask`).

## How to run

```powershell
python scripts/run_all.py            # step 1 (artefacts; already built)
docker compose up --build            # step 2: UI http://localhost:8080 (or $env:UI_PORT), API http://localhost:8000
cd frontend; npm ci; npm run dev     # local dev UI on http://localhost:5173 (proxies /api to :8000)
```
