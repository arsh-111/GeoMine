# GeoMine — Architecture and Sequence Diagrams

All diagrams were drawn from the code at commit `3eb9f2f`. The system has **no database, message queue, cache
server, vector store or agent framework**. Persistent state is files on disk:

| Format | Holds |
|---|---|
| Parquet | per-cell tables |
| JSON | metadata, layer lists, failure cases |
| joblib | fitted models |
| PNG | map overlays |
| GeoJSON | deposit points |

`docs/GEOMINE_SOURCE_OF_TRUTH.md` has the full detail.
![alt text](image.png)
## 1. Overall system

```mermaid
flowchart LR
  subgraph S1["Step 1: offline pipeline (docker run geomine-pipeline python scripts/run_all.py)"]
    RAW[(data/raw: GA gdb zip + Appendix A xlsx + ref files)] --> RUN[run_all.py: 15 steps as subprocesses]
    RUN --> ART[(data/processed + data/outputs)]
    RUN --> REP[(reports/)]
  end
  subgraph S2["Step 2: docker compose up"]
    ART -->|./data mounted read-only| API[api container: FastAPI + ArtefactStore + Analyst]
    FE[frontend container: nginx + built React app] -->|/api/* proxy| API
    MCPS[mcp container, profile mcp] -.same image and code.-> ART
    OLL[ollama container, profile ollama] -.optional.- API
  end
  User((Browser)) --> FE
  API -.opt-in HTTPS, LLM_PROVIDER=groq.-> GROQ[(api.groq.com)]
  MCPClient((MCP client)) -.stdio or HTTP /mcp.-> MCPS
```

**Why the offline and online stages are separate:**
- **Cost.** About 21–25 minutes of GDAL work and model fitting, against millisecond lookups.
- **Reproducibility.** Validated artefacts are served as they are, never recomputed.
- **Fail fast.** The API refuses to start without artefacts (`GEOMINE_STRICT_STARTUP=true`).
- **Explicit run model.** CLAUDE.md §1 forbids silent training inside `docker compose up`.

## 2. Offline pipeline and data lineage

```mermaid
flowchart TD
  D[download: checksums] --> SM[smoke: GDAL >= 3.7] --> INV[inventory --no-stats] --> LA[layer_audit: feature / baseline_only / excluded]
  LA --> GR[grid: 434x479, 191,718 valid cells]
  GR --> LB[labels: 25 strict positive cells, 113 known deposits]
  GR --> FT[features: 31 layers average-warped, /1000]
  FT --> BL[baseline: max, fuzzy OR, eps-clipped geometric mean]
  GR --> GAR[ga_reference: 10 GA maps, comparison only]
  FT & BL & GAR & LB --> TE["train_evaluate: spatial CV (A, B, GBDT, PUBAG in parallel folds), bootstrap, selection, final fits"]
  TE --> FA[failure_analysis]
  FT & LB --> UN[uncertainty: 55 Model A refits]
  FT & LB --> BS[baseline_sensitivity: exploratory]
  BL & TE & UN & GAR & LB --> EX["explanations: cell_table.parquet (160 cols) + manifest.json"]
  EX --> LY[layers: 11 PNG in EPSG:3857 + layers.json + deposits.geojson]
  TE -. optional --with-optional .-> AB[ablations]
```

## 3. Runtime request flow (`GET /explain`)

```mermaid
sequenceDiagram
  participant U as Browser (MapView click)
  participant N as nginx
  participant A as FastAPI route /explain
  participant S as services.explain
  participant ST as ArtefactStore
  U->>N: GET /api/explain?lat&lon
  N->>A: GET /explain (prefix stripped)
  A->>A: Query validation (study-area bounds) → 422
  A->>A: store_dep → 503 if artefacts missing
  A->>S: explain(store, lat, lon)
  S->>ST: locate: GridSpec.lonlat_to_cell (4283→3577→floor→valid) → index[row,col]
  ST-->>S: table row (or None → NotInGrid → 404)
  S->>S: top_drivers, flags, reliability_reasons, ML blocks, GA reference
  S-->>A: Explanation (Pydantic)
  A-->>U: JSON → selectionReducer(success) → ExplainPanel
```

## 4. Backend module dependencies

```mermaid
flowchart BT
  cfg[src/utils/config.py] --> grid[preprocessing/grid.py]
  cfg --> la[features/layer_audit.py]
  la --> bf[features/build_features.py]
  la --> base[models/baseline.py]
  base --> batt[explanations/baseline_attrib.py]
  bf --> drv[explanations/drivers.py]
  base --> drv
  bf --> cov[explanations/coverage.py]
  grid --> store[api/store.py]
  drv --> store
  store --> svc[api/services.py]
  drv --> svc
  cov --> svc
  schemas[api/schemas.py] --> svc
  svc --> tools[analyst/tools.py]
  tools --> prov[analyst/providers/*]
  router[analyst/router.py] --> prov
  grounding[analyst/grounding.py] --> service[analyst/service.py]
  prov --> service
  tools --> service
  service --> main[api/main.py]
  svc --> main
  svc --> mcp[mcp_server.py]
  tools --> mcp
  service --> mcp
  ev[models/evaluate.py] --> pu[models/pu_logistic.py]
  cv[models/spatial_cv.py] --> pu
  ev --> sel[models/selection.py]
```

**Pipeline-only modules:** `models/pu_logistic.py`, `models/spatial_cv.py`, `models/evaluate.py`,
`models/selection.py` and `explanations/ml_attrib.py`. They are used by the scripts and not imported at API
runtime.

## 5. Frontend component hierarchy

```mermaid
flowchart TD
  main[main.tsx] --> App
  App --> Header[header: 'relative ranking, not probability']
  App --> Rail[aside rail: Tabs]
  Rail --> TL[TargetList: n, min km, list → focus/flyTo]
  Rail --> LC[LayerControls: base layer, overlays, opacity]
  App --> MV[MapView: MapLibre, PNG image sources, deposits, targets, selected cell]
  App --> LG[Legend]
  App --> Insp[aside inspector: Tabs]
  Insp --> EP[ExplainPanel: score, components, drivers, coverage, ML, GA]
  Insp --> AP[AskPanel: presets Q1–Q10, chat, history ≤ 6, New conversation, citations]
  App --> FT[Footer: CC BY 4.0 attribution]
  App -.only backend access.-> CL[api/client.ts → /api/*]
  App -.state machine.-> SR[state/selection.ts]
```

## 6. AI Analyst execution flow

```mermaid
sequenceDiagram
  participant C as Client (/ask or MCP ask_analyst)
  participant An as Analyst.ask
  participant G as router.guard
  participant L as LLM provider (Groq / Ollama)
  participant T as Toolbox → services
  participant V as GroundingValidator
  participant D as DeterministicProvider
  C->>An: question, context?, history[≤6]
  An->>G: guard(question)
  alt guarded (override / probability / market / unavailable data)
    An->>D: answer_guard (may call explain_cell)
  else cell question without a location
    An->>D: route → "needs_location" → "Which location do you mean?"
  else LLM_PROVIDER in {groq, ollama}
    An->>L: answer(question, context, toolbox, history)
    loop up to 4 tool rounds
      L->>T: tool call (JSON args)
      T-->>L: JSON result (recorded)
    end
    L-->>An: draft
    An->>V: check(draft, tool results + context + places, user questions)
    alt ungrounded (once)
      An->>L: revise(draft, feedback)
      L-->>An: rewrite → V.check
    end
    alt still ungrounded, or ProviderError (key, timeout, 429, malformed)
      An->>D: deterministic answer (fallback_used = true)
    end
  else deterministic provider
    An->>D: route → tools → template
  end
  An->>V: final check
  alt ungrounded
    An-->>C: withheld message, grounded = false
  else grounded
    An-->>C: answer + tool_calls + citations + attempts + grounding
  end
```

## 7. MCP architecture

```mermaid
flowchart LR
  Client((MCP client)) -->|stdio, or streamable HTTP :8001/mcp| F[FastMCP 'geomine']
  F --> T1[get_metadata, get_cell, explain_cell, get_targets, compare_regions, get_model_metrics]
  F --> T2[get_health, get_layer]
  F --> T3[get_feature_importance]
  F --> T4[ask_analyst]
  T1 --> TB[Toolbox.call: same validation as /ask] --> SVC[services]
  T2 --> ST[ArtefactStore, cached]
  T3 --> SVC
  T4 --> AN[Analyst.ask: same pipeline as /ask]
  SVC --> ST
```

**The analyst does not use MCP.** `/ask` calls the `Toolbox` in-process. MCP is a separate, optional entry point
over the same code.

## 8. Docker deployment

```mermaid
flowchart TB
  subgraph Host
    DATA[(./data)]
    ENV[.env, untracked: ports, LLM_PROVIDER, GROQ_API_KEY]
  end
  subgraph Compose["docker-compose.yml"]
    API["api (geomine-api; Dockerfile target api)<br/>uvicorn :8000, healthcheck /health<br/>GEOMINE_STRICT_STARTUP=true"]
    FEC["frontend (geomine-frontend)<br/>nginx :80 → host ${UI_PORT:-8080}<br/>depends_on api healthy"]
    MCPC["mcp (profile mcp)<br/>python -m src.mcp_server :8001"]
    OLC["ollama (profile ollama)<br/>volume ollama_models"]
  end
  PIPE["geomine-pipeline (Dockerfile target pipeline)<br/>pixi env in /env; repo bind-mounted at /app"]
  DATA -->|ro| API
  DATA -->|ro| MCPC
  ENV --> API
  PIPE -->|writes| DATA
  FEC -->|/api proxy| API
```

**Images.** The pipeline image and the api image are each 2.29 GB (pixi conda-forge environment). The frontend
image is 95 MB.

**Ports.**

| Service | Default port | Note |
|---|---|---|
| API | 8000 | |
| UI | 8080 | the developer's `.env` uses 8081 |
| MCP | 8001 | |
