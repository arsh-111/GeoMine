# GeoMine: explainable IOCG prospectivity for Tennant Creek – Mount Isa
![alt text](image-1.png)
**Track: AI/ML.** The work concentrates on modelling, positive–unlabelled (PU) handling, spatial cross-validation, uncertainty, ablations, an honest comparison with GA's maps, exact attributions and a grounded analyst. The map UI is kept simple on purpose.

The prototype ranks 191,718 cells of 2 km (EPSG:3577) across the Tennant Creek – Mount Isa region for iron-oxide copper-gold (IOCG) potential. It uses two Geoscience Australia downloads: the IOCG mineral-potential package and Appendix A of the major mineral deposits list.
- **The served score is a label-free mineral-system baseline.** It combines the source, energy, pathway and deposition components in a weighted geometric mean, with an exact per-layer explanation.
- **It was validated against two PU logistic models, a GBDT and both of GA's maps,** under 50 km spatial block CV with bootstrap confidence intervals. None of the data-driven models beats the baseline significantly, and the 30-layer model fails cross-district transfer (`REPORT.md`).
- **A FastAPI service and a React/MapLibre map** show the score, components, uncertainty, targets and explanations.
- **An experimental PU-bagging ensemble** (20 logistic regressions, fold-internal 20:1 background bags) was added and evaluated under a selection rule written before the run. It did not qualify (mean-fold AUC 0.870 vs the baseline's 0.903), so it is served only as a labelled comparison layer (`docs/ml_upgrade.md`).
- **A grounded analyst answers questions** through the same API. The default deterministic mode, a local LLM (Ollama) or the opt-in hosted Groq LLM drafts the answer, and a numeric grounding check vets it.

Scores are a **relative ranking, not a probability**.

| | |
|---|---|
| Results and method | [`REPORT.md`](REPORT.md) (4 pages) and `reports/*.md` |
| Analyst evaluation | [`eval/README.md`](eval/README.md) |
| How AI tools were used | [`AI_USAGE.md`](AI_USAGE.md) |
| Codebase walkthrough (flows, key files, how to extend) | [`docs/codebase_walkthrough.md`](docs/codebase_walkthrough.md) |
| ML upgrade (PU bagging, selection rule, MCP, rollback) | [`docs/ml_upgrade.md`](docs/ml_upgrade.md), [`docs/model_selection_protocol.md`](docs/model_selection_protocol.md) |

## Quickstart (Docker, PowerShell or bash)

```powershell
git clone <repo-url> Geomine; cd Geomine
docker build --target pipeline -t geomine-pipeline .
docker run --rm -v "${PWD}:/app" geomine-pipeline python scripts/run_all.py   # step 1: build artefacts
docker compose up --build                                                   # step 2: API + map UI
# open http://localhost:8080   
#(API: http://localhost:8000/docs)
```

## Local run (no Docker)

Runs the same two steps directly on your machine with [pixi](https://pixi.sh), which installs Python 3.11 and the GDAL ≥ 3.7 stack from the same `pixi.lock` as the Docker image. You also need Node.js LTS for the UI.

```powershell
git clone <repo-url> Geomine; cd Geomine
pixi install --locked                 # Python + GDAL/geo stack (one-off)
pixi run smoke --skip-gdb             # checks GDAL >= 3.7 (geodatabase check needs step 1's download)
pixi run pipeline                     # step 1: build artefacts into data/ and reports/
pixi run api                          # step 2a: API on http://localhost:8000 (OpenAPI at /docs)
```

In a second terminal, start the UI:

```powershell
cd frontend
npm ci
npm run dev                           # step 2b: UI on http://localhost:5173
```

- **Step 1** downloads about 100 MB from GA and verifies the size and SHA-256 of each file. It then runs every step: inventory, layer audit, grid, labels, features, baseline, GA reference, training/CV, failure analysis, uncertainty/ablations, explanations and overlays. Outputs go to `data/` (gitignored) and `reports/`.
  - Disk: about 6 GB once data are extracted.
  - Time (mandatory steps, uncached, downloads included, 16 GB laptop without a GPU): **21.0 and 24.9 min measured** in two valid clean runs on 2026-12-07, plus about 9 s for `docker compose up`. The five spatial-CV folds are fitted in parallel processes, which took training and validation from 11–19 min down to 7–8 min. Step times vary up to 2–3× with host load. Exact raster statistics in the inventory (19 min) are used by no later step and are optional (`python scripts/inventory.py`).
  - Optional: `python scripts/run_all.py --with-optional` adds the exploratory component ablations (`reports/ablation_uncertainty.md`, about 8 min).
- **Step 2** runs no pipeline work. The API container refuses to start (exit 3) if step 1 has not produced its artefacts.
- **Port already in use?** Set a different host port:
  - PowerShell: `$env:UI_PORT="8081"; docker compose up --build`
  - bash: `UI_PORT=8081 docker compose up --build`
  - Use `API_PORT` likewise for the API.
- **With `make`:** `make all`, `make up`, `make test`, `make eval`.



- The Vite dev server proxies `/api` to `http://localhost:8000`, as nginx does in Docker, so no CORS setup is needed. If the API runs somewhere else, set `GEOMINE_API_URL` before `npm run dev`.
- Analyst settings are read from environment variables (see the env table below). Default `LLM_PROVIDER=deterministic` needs no setup. For a host Ollama, set `LLM_PROVIDER=ollama`, `OLLAMA_BASE_URL=http://localhost:11434` and `OLLAMA_MODEL`.
- The API reads artefacts from `data/` in the repo. Set `GEOMINE_DATA_DIR` to use another folder.
- Tests and checks: `pixi run test`, `pixi run lint`, `pixi run eval`; in `frontend/`: `npm test`, `npm run typecheck`, `npm run lint`.
- **Windows:** Smart App Control can block the unsigned conda-forge DLLs that pixi installs. If imports fail with a DLL-load error, run the commands in WSL2 or use the Docker quickstart above.

## Architecture
![GeoMine overall system architecture](docs/architecture/01_overall_system.png)
| Path | Contents |
|---|---|
| `scripts/` | pipeline steps; `run_all.py` is the single entry point |
| `src/` | `ingestion`, `preprocessing`, `features`, `models`, `explanations`, `api`, `analyst`, `utils` |
| `configs/` | data sources and checksums, deposit classes, the layer → component map, places/zones, explanation rules, analyst rules |
| `frontend/` | React 19 + TypeScript + Vite + MapLibre; typed client generated from `frontend/openapi.json` |
| `eval/` | analyst evaluation harness, results and transcripts |
| `tests/` | pytest suite |

## API

All endpoints are typed (Pydantic). OpenAPI is served at `/docs`; through the UI's nginx, the prefix is `/api`.

| Endpoint | Purpose |
|---|---|
| `GET /health` | status, model versions, active LLM provider, missing artefacts |
| `GET /meta` | region, grid, CRS, sources, model versions, validation metrics (incl. deposits tested), attribution |
| `GET /cell?lat=&lon=` | score, percentile, components, confidence for one cell |
| `GET /explain?lat=&lon=` | adds the exact decomposition, top 3 layer-level drivers, coverage flags, Model A/B attributions and read-only GA values |
| `GET /targets?n=&min_km_from_known=&bbox=&model=` | spatially separated top cells with one-line reasons; distance to known deposits is a post-hoc filter; `model=model_PUBAG` ranks by the experimental PU-bagging model |
| `GET /models` | every model with role (served / comparison / experimental), version, attribution method, out-of-fold metrics and the selection-rule outcome |
| `GET /layers`, `/layers/{name}.png`, `/layers/{name}/meta` | pre-rendered overlays (score, 4 components, Models A/B, PU bagging, confidence, uncertainty, PU member disagreement) with bounds and legend |
| `GET /layers/deposits.geojson`, `/layers/targets.geojson` | deposits and targets |
| `POST /ask` | analyst answer, tool calls, citations, `provider`, `fallback_used`, `grounded` |

Errors:
- **422:** lat/lon outside the study area, a bad bbox, or `n` out of range.
- **404:** a point outside the 2 km grid footprint.
- **503:** artefacts missing, or the LLM unavailable with fallback disabled.

## Environment variables

Copy `.env.example` to `.env`; Compose reads it. No variable is needed for the default offline run.

| Variable | Default | Meaning |
|---|---|---|
| `LLM_PROVIDER` | `deterministic` | `deterministic` (offline, rule-based), `ollama` (local LLM) or `groq` (opt-in hosted LLM) |
| `LLM_FALLBACK_TO_DETERMINISTIC` | `true` | after a timeout, retries or an ungrounded answer, answer deterministically and set `fallback_used` |
| `LLM_TIMEOUT_S` / `LLM_MAX_RETRIES` | `60` / `1` | per-request timeout; retries (at least 1) |
| `OLLAMA_BASE_URL` | `http://host.docker.internal:11434` | host Ollama; use `http://ollama:11434` with `docker compose --profile ollama up` |
| `OLLAMA_MODEL` | empty (`.env.example`: `qwen2.5:1.5b`) | local model name; the only model measured is `qwen2.5:1.5b` |
| `OLLAMA_TOOL_MODE` | `prompt` | `prompt` (tool schema in the system prompt) or `native` (Ollama tools API) |
| `GROQ_API_KEY` | empty | Groq key for `LLM_PROVIDER=groq`; put it **only** in your untracked `.env`. Missing key → deterministic fallback |
| `GROQ_MODEL` | `openai/gpt-oss-20b` | Groq model (OpenAI-compatible chat completions, native tool calling) |
| `GROQ_MAX_WAIT_S`, `GROQ_RATE_LIMIT_RETRIES` | `20`, `2` | On a 429, wait for `retry-after` / reset headers up to this long, this many times, then fall back |
| `GEOMINE_STRICT_STARTUP` | `true` | API exits if step-1 artefacts are missing (else data endpoints return 503) |
| `GEOMINE_DATA_DIR` | `data` | artefact directory (local runs) |
| `API_PORT` / `UI_PORT` / `MCP_PORT` | `8000` / `8080` / `8001` | host ports in Compose (`MCP_PORT` only with `--profile mcp`) |
| `MCP_TRANSPORT`, `MCP_HOST` | `stdio`, `127.0.0.1` | MCP server transport (`stdio` or `streamable-http`) and bind address; the compose `mcp` service sets `streamable-http` on `0.0.0.0` inside the container |

**LLM providers:** the default is `deterministic`, which needs no setup and no network. The optional local provider is **Ollama**, measured with `qwen2.5:1.5b` on a 16 GB CPU laptop. Its own answer passed grounding on 4 of 15 tool-routed questions; the rest fell back (`eval/README.md`). No hosted or paid LLM service is used by default. **Opt-in Groq (hosted, free tier):** `LLM_PROVIDER=groq` with `GROQ_API_KEY` uses `openai/gpt-oss-20b` through Groq's OpenAI-compatible chat completions with native tool calling. The question, up to 6 earlier turns of the same conversation, and that request's tool outputs are sent to Groq. To get a key, sign in at https://console.groq.com/keys and paste the key into your untracked `.env` (`GROQ_API_KEY=...`, with no comment on the same line). The key is never logged or returned. Run the evaluation with `docker run --rm --env-file .env -e GROQ_MAX_WAIT_S=60 -v "${PWD}:/app" geomine-pipeline python eval/run_eval.py --provider groq --pause-s 20`.

**Analyst agent loop:**
1. **Policy guard.** Questions about drilling, tenure, prices, probability or rule overrides never reach the LLM.
2. **LLM tool loop.** The LLM chooses tools; each call is validated and executed in-process by the same services as the REST routes; the loop is bounded.
3. **Grounding validator.** Every number in the answer is checked against the tool outputs, as are labels: a percentile may not be called a score, and AUC is not accuracy. Wording rules apply too: no probability, guarantee or "confirmed negatives".
4. **One rewrite.** On a grounding failure the LLM gets one rewrite, with the unsupported claims listed.
5. **Deterministic fallback.** If the rewrite still fails, the deterministic answer is used. If even that is ungrounded, the answer is withheld.

Earlier turns are context only: their numbers are never accepted as evidence. Without an LLM, with a missing or invalid key, on 429 or timeout, the analyst answers deterministically and flags `fallback_used`; the map, explanations and targets do not depend on the LLM.

Groq results (`openai/gpt-oss-20b`, all on 2026-12-07; details in `eval/README.md` and `eval/groq_post_refactor/README.md`):

| Run | Q1–Q10 | R1–R8 | Unseen + paraphrases | Multi-turn turns | Numbers supported | LLM answer accepted |
|---|---|---|---|---|---|---|
| Initial (code before the analyst fixes) | 8/10 | 6/8 | — | — | — | — |
| Final (full question set) | 10/10 | 6/8 | 10/10 | 4/4 | 511/511 | 24 of 28 |
| After the `Analyst.ask` refactor (Q1–Q10 only, 65 s pause) | 10/10 | not run | not run | not run | 163/163 | 6 of 7 |

- **Grounding.** No final answer in either run contained an unsupported number. The final run had 27 answers with numbers and 5 without; the refactor run had 8 with and 2 without.
- **Fallback.** In the final run, 4 tool-routed questions fell back to the deterministic answer (2 grounding failures, 2 empty model responses). After the refactor only Q4 fell back, because it failed grounding.
- **Failures.** R5 and R8 fail in the final run: R5 fails the count check, and R8 misses two required caveats (deposit knowledge, "not used in scoring").
- **Rate limits.** A second post-refactor run with a 5 s pause (`eval/groq_post_refactor/run1_rate_limited/`) also passed 10/10 (184/184 numbers supported). The LLM answer was accepted on only 1 of 7 tool-routed questions, though: Groq's free-tier per-minute token limit (HTTP 429) pushed the other 6 to the deterministic answer. Use `--pause-s` of about 60 s on the free tier.
- **Policy guard.** Q6, Q7 and Q10 are always answered deterministically and never reach Groq.

## Tests and evaluation

```powershell
docker run --rm -v "${PWD}:/app" geomine-pipeline pytest -q                       # Python suite (data tests skip if step 1 not run)
docker run --rm -v "${PWD}:/app" geomine-pipeline ruff check src scripts tests eval
docker run --rm -v "${PWD}:/app" geomine-pipeline python eval/run_eval.py --provider deterministic
cd frontend; npm ci; npm run typecheck; npm run lint; npm test; cd ..             # also enforced in the frontend image build
```

The tests cover:
- **Leakage guards:** the feature denylist and provenance, train-fold-only fitting, and a baseline with no label input.
- **Spatial folds:** block size, buffer, and no overlap between train and test.
- **Labels and grid:** label counts and de-duplication; grid/CRS round-trips.
- **Explanations and metrics:** exact explanation sums; metrics on toy cases with known answers.
- **API:** every endpoint, with 422/404/503 errors.
- **Analyst:** provider selection, timeout, retry and fallback with a mocked Ollama (labelled as such), plus the grounding validator.
- **Frontend:** Vitest for the UI.
- **PU bagging and selection:** bags drawn only from the training fold's PU background, reproducibility, ensemble maths, serialization, exact integrated-gradients reconstruction, selection-rule behaviour (`tests/test_pu_bagging.py`).
- **MCP:** a real stdio session against `python -m src.mcp_server`: tool discovery, calls, and equality with the REST service (`tests/test_mcp_server.py`).

**MCP server** (optional): `docker compose --profile mcp up mcp` serves streamable HTTP at `http://localhost:8001/mcp`; for stdio clients use `docker run --rm -i -v "${PWD}/data:/app/data:ro" geomine-api python -m src.mcp_server`. Tools: `get_health, get_metadata, get_cell, explain_cell, get_targets, compare_regions, get_layer, get_model_metrics, get_feature_importance, ask_analyst`.

## Decisions and trade-offs
- **Grid = GA's raster footprint** (191,718 valid cells), not the brief's larger bbox (~330,000). Outside the footprint there is no input data.
- **Strict labels:** Appendix C group *Iron oxide copper-gold* gives 28 deposits in 25 cells. A 4-deposit sensitivity set is reported only.
- **Served score = label-free baseline:** the ML models are not significantly better and Model A fails district transfer. Models A and B are shown alongside.
- **Equal component weights,** chosen a priori. GA's criteria weights are stored as metadata only, because GA chose them knowing the deposits.
- **S4 ≡ T1a:** kept in both baseline components (GA rationale) but fed once to the ML models. This drives the Tennant Creek-heavy target list.
- **Sea cells are kept;** a hand-drawn offshore polygon only flags them and excludes them from targets.
- **PNG overlays with nearest resampling** are crisp at 2 km (checked at zoom 6, 9 and 11), so no XYZ tiles are needed.
- **Analyst:** the deterministic provider is the default. The LLM is optional and always followed by the grounding check. Ollama runs in prompt mode because Ollama 0.40.19's native tools mode dropped `qwen2.5:1.5b`'s tool calls.

## Limitations
- **Small N:** 25 positive cells in two clusters, so confidence intervals are wide. AUC against unlabelled cells is biased.
- **Saturated top end:** many cells score 100. Deposition is at the ε floor in 87 % of cells, so deposits under cover (the Cloncurry district) rank low.
- **AusLAMP layers (S6, P4)** saturate over the sea and act as a district signature in Model A.
- **The local 1.5B LLM rarely answers in a grounded way by itself.** Final answers stay correct through the guardrail and fallback.
- **The UI is desktop-first.** Mobile polish, CI and a hosted demo were not done.

## Another week
- Add continuous deposition evidence (magnetic/gravity gradients) to lift the floor under cover.
- Select district-invariant features with leave-one-district-out.
- Calibration diagnostics and a "what would change this score" counterfactual.
- Pipeline caching.
- A larger local model where memory allows.
- CI, and a swipe comparison with GA's maps.

## Attribution
Contains data from Geoscience Australia, licensed under CC BY 4.0.
- Murr et al. (2019), IOCG mineral potential assessment, Tennant Creek – Mount Isa. Geoscience Australia, catalogue record 130587.
- Huston et al. (2021; 2024 update), Major Australian mineral deposits. Geoscience Australia, catalogue record 149917.
- Towards Geospatial Foundational Models for Mineral Prospectivity Mapping (https://arxiv.org/pdf/2406.12756)
- Basemap © OpenStreetMap contributors.
