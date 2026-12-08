# AI usage log

This file records which AI tools were used, for what, where a human decided or overrode something, and how outputs were checked. Hours are **not estimated by the AI**; the developer fills them in.

## Tools

| Tool | Role | Where |
|---|---|---|
| **Claude Code** (Anthropic CLI agent; Claude Opus model, `claude-opus-5-5` in the Phase 6–7 sessions; developer to confirm the model used in earlier sessions) | Coding agent. It read data and metadata, proposed a plan for each phase, wrote code, tests and docs after approval, ran Docker commands, and verified in headless Chrome. | all phases |
| **Ollama `qwen2.5:1.5b`** (local, CPU) | The LLM *under test* inside the analyst (`LLM_PROVIDER=ollama`). It is not used to write code or documents. | Phase 6 eval |
| **Groq `openai/gpt-oss-20b`** (hosted, free tier, opt-in) | The LLM *under test* inside the analyst (`LLM_PROVIDER=groq`, CLAUDE.md §1 amendment). It is not used to write code or documents. | Analyst completion and eval (2026-12-07) |
| Other AI tools used by the developer (for example, for drafting `CLAUDE.md` or prompts) | *To be filled in by developer* | – |

**Working protocol** (`CLAUDE.md` §15):
1. A plan was presented for every phase: files, risks, acceptance criteria.
2. The developer approved it or chose between options before code was written.
3. The agent implemented, ran tests and checks, and reported in a fixed format: files, decisions, commands, test outcomes, known issues.
4. Results were committed per phase on a feature branch.

## Log per phase

Dates are commit dates; the **Hours** column is for the developer.

| Phase | Commit(s) | What the AI produced | Human decisions / overrides | Hours |
|---|---|---|---|---|
| 0 Setup | `ee037df` | – | Developer wrote/supplied `CLAUDE.md` (locked decisions, rules, acceptance questions) | *to be filled in by developer* |
| 1 Environment & data audit | `de36bd9`, `6880d25` (2026-12-04) | GDAL smoke test, scripted downloads with SHA-256, inventory of 87 layers, layer audit, 2 km grid, labels with per-step counts | **Docker-only execution** (keep Windows Smart App Control enabled); **grid = GA raster footprint** (not the brief's bbox); **strict labels = principal group IOCG** (+ sensitivity set reported only); **keep sea cells**, documented as a limitation | *to be filled in by developer* |
| 2 Features & baseline | `aa98fd4` (2026-12-04) | 31-feature table, label-free baseline with exact log decomposition, leakage-guard tests | Approved a-priori design (max → fuzzy OR → equal-weight geometric mean); **S4 ≡ T1a kept in both baseline components, dropped once from the ML features** | *to be filled in by developer* |
| 3 ML & spatial validation | `09e1fbb` (2026-12-04) | PU logistic Models A/B, GBDT, 50 km block CV with buffer and nested C, bootstrap CIs, GA comparison, LODO, failure analysis, uncertainty and ablations | Approved validation design; GBDT keep-rule fixed **before** running; accepted the negative results as reported | *to be filled in by developer* |
| 4 Explanations & API | `cc36fe6` (2026-12-05) | Exact attributions, reliability flags, FastAPI endpoints, overlays, Docker API stage | **Served score = label-free baseline** (A/B shown alongside); approximate hand-drawn offshore polygon; `min_km_from_known` uses all 113 in-grid deposits | *to be filled in by developer* |
| 5 Map UI | `dd8e42b` (2026-12-05) | React + MapLibre UI, typed OpenAPI client, nginx service, Vitest tests, headless-browser checks | **OSM raster basemap** (option a) with an offline fallback | *to be filled in by developer* |
| 6 Grounded analyst & eval | `b458818` (2026-12-05) | Analyst (guard, tools, deterministic and Ollama providers, grounding validator, fallback), `POST /ask`, AskPanel, eval harness | Q1–Q10 primary + reviewer set secondary; **measure the existing `qwen2.5:1.5b` without pulling larger models**; in-process tools; Compose default `host.docker.internal`; re-run the Ollama eval after the low-memory kill ("option A") | *to be filled in by developer* |
| 7 Packaging & docs | this branch (`phase7-packaging-docs`) | Clean-clone reproducibility run, `REPORT.md`, `README.md`, this file, demo script, Makefile | **No 7B model** (memory); full clean-clone check (option a); hours left to the developer; Makefile added; hosted-LLM comparison (Groq/Gemini) **deferred**, since it conflicts with the locked LLM decision and is not approved | *to be filled in by developer* |
| ML upgrade | `a2eecac`..(this branch `upgrade/mlpipeline`, 2026-12-07) | Audit of repo vs research notebook; selection protocol committed before experiments; PU-bagging ensemble with fold-internal bags; split checks; model card; baseline sensitivity; ensemble integrated gradients; `/models`, PU targets, analyst model tools; FastMCP server; UI layer; before/after benchmarks; clean-clone run | Approved the plan; **fixed C = 1 headline, alternatives exploratory**; selection rule may not be changed after results; **served model stays baseline** (rule outcome); Docker-only execution; leave the external `geomine-mcp` image untouched | *to be filled in by developer* |
| Analyst completion & audit | `a40f16b`.. (2026-12-07) | Groq tool loop with one bounded rewrite and withheld answers, multi-turn history, label/wording grounding, initial vs final Groq eval (unseen, paraphrase, multi-turn), chat thread UI, browser checks, clarification for location-less questions, R8 criterion fix with a disclosed re-score, `--no-stats` inventory in the pipeline, submission audit | Groq key in the untracked `.env` only; R5/R8 reported as executed, re-scored only with a disclosed fix; no new models or frameworks | *to be filled in by developer* |
| Runtime optimisation & cleanup | `1e1bc29`.. (2026-12-07) | Profiling, parallel spatial-CV folds, a rejected threaded layer audit (GDAL concurrency error, reverted), Analyst.ask/train_evaluate readability refactor, fold-isolation test, four clean benchmarks (one invalidated by laptop standby), byte-level equivalence checks, Groq re-run, codebase walkthrough | Accepted the float-level OOF tolerance (metrics identical) instead of slower thread matching; no methodology, label or dependency changes | *to be filled in by developer* |

## Where the AI was wrong, and how it was caught

| Phase | Mistake | Caught by | Fix |
|---|---|---|---|
| 1 | Guessed GA code `D` = deposition, `T` = thermal | Decoding GA's assessment-criteria workbook during the layer audit | Corrected to D = energy, T = deposition; recorded in `reports/phase1_summary.md` |
| 4 | First reliability rule was degenerate (96 % of cells thin, 91 % low) | Reviewing flag distributions before use | Revised once, using label-free distributions only (`configs/explanations.yaml`) |
| 5 | Production build could not load the MapLibre worker; nginx served `.mjs` with the wrong MIME type; a 422 showed raw JSON | Headless-Chrome check of the built Docker UI (unit tests passed) | `setWorkerUrl`, an nginx MIME rule, a friendly error message |
| 6 | Shell heredoc edits turned regex `\b` into backspace characters | Failing unit tests | Re-edited with the file editor and verified |
| 6 | The grounding check accepted LLM answers that used **no tool at all** (6 in eval run 1, including an invented layer name) | Reading eval run 1 transcripts | Rule: no successful tool call means ungrounded, plus a test. Run 1 kept in `eval/archive/` |
| 6 | Eval criterion for R4 rejected the plural "deposits" | Inspecting a failed check | Regex fixed; `tests/test_eval_checks.py` checks that criteria fail wrong answers |
| 6 | The agent's own summary misquoted run-1 figures | Re-checking against the archived JSON | Corrected to 10/15 accepted, 6 tool-less, 4 meeting the criteria |
| Upgrade | A line filter used to stage only the agent's `pyproject.toml` hunk also staged the developer's uncommitted notebook dependency | Checking `git diff --cached` before committing | Unstaged and re-applied only the `mcp` line; the developer's change stays uncommitted |
| Upgrade | The Explain panel's PU driver list reused the baseline `.drivers` class, so the baseline test counted 6 drivers | Failing Vitest | Separate `.pu-drivers` list with its own test |
| Upgrade | PU-bagging target answers omitted the PU percentile and did not name the ranking model | Manual analyst spot-check | Template shows the PU percentile and says the served score is the baseline |
| Analyst | Groq returned 401: `docker run --env-file` kept an inline `# comment` as part of the key | Connectivity test (key length checked, never printed) | Settings take the first token of the key; tested |
| Analyst | Grounding split "17 428" (narrow no-break space) into 17 and 428 | Initial Groq eval (Q4) | Unicode thousands separators handled; regression test |
| Analyst | Heredoc edits again collapsed the regex word boundary `\b` into a backspace (YAML eval criteria) | Deterministic eval failures | Single-quoted YAML, file-editor edits |

## How outputs were verified
- **Numbers:** every figure in `REPORT.md`, `README.md` and the reports is copied from script outputs (`reports/*.md`, `data/outputs/manifest.json`, `eval/results_*.json`) or from live API responses, never typed from memory.
  - The top-10 target table was pulled from `/targets` while writing.
- **Tests:** pytest covers leakage guards, folds, labels, grid/CRS, exact explanation sums, metrics on toy cases, every API endpoint and the analyst. The Ollama provider tests are mocked and labelled as such.
  - Frontend: Vitest, `tsc` and ESLint, also enforced in the frontend Docker build.
  - Test results are only reported after being run.
- **End-to-end:** the clean `git clone` reproducibility run, with artefacts compared against the development build (`reports/phase7_reproducibility.md`).
  - Docker Compose health checks.
  - Headless-Chrome walkthroughs with screenshots (`reports/figures/phase5`, `phase6`).
- **Analyst:** real `POST /ask` responses for both providers; the grounding result and failure reason are stored per question (`eval/`).
- **Report length:** `REPORT.md` was rendered to A4 PDF (`scripts/render_report_html.py` + headless Chrome) and is 4 pages.
