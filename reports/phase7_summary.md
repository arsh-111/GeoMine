# Phase 7: packaging, final documentation and demo prep, status (2026-12-05)

## Delivered
| Item | Status | Evidence |
|---|---|---|
| Clean-checkout two-step run | **executed, passed** | `reports/phase7_reproducibility.md` (see below) |
| `REPORT.md` | written; **4 A4 pages** in a headless-Chrome PDF print | `scripts/render_report_html.py` (print renders are gitignored) |
| `README.md` | written | track, summary, ≤ 5-command quickstart, Mermaid architecture, API table, env-var table, port overrides, tests, decisions, limitations, "another week", attribution |
| `AI_USAGE.md` | written | tools, per-phase log, human decisions, AI mistakes and how they were caught, verification methods; **hours column left for the developer** |
| `docs/demo_script.md` | written | 4:45 shot list using only flows verified in Phases 5–6 and on the clean stack |
| `Makefile` | added | `image all test eval up down`; the README leads with plain Docker commands (Windows has no `make`) |
| `TASKS.md` | updated | Phase 7 done; demo recording, hours and the hosted-LLM comparison are open |

## Reproducibility, in brief
- **Step 1:** in a fresh clone, all 14 steps passed in **44 min 34 s**. The GA downloads all match the pinned SHA-256 checksums.
- **Artefacts:** every data artefact (29 files) is **byte-identical** to the development build. `manifest.json` differs only in its timestamp.
- **Stale reports found:** 3 committed reports were out of date (the download manifest from before checksum pinning, and the old note wording in `layer_audit.csv`). The refreshed copies are committed.
- **Step 2:** Compose on `UI_PORT=8081` gave a healthy API.
  - The UI, `/api/health`, `/api/explain` and `/api/ask` work through nginx.
  - The headless-Chrome render shows no console errors.
  - The API exits with code 3 when `data/` is empty.
- **Tests in the clone:** 174 pytest tests passed; deterministic eval 10/10 and 8/8.

## Not done, and why
- **Demo video not recorded:** the developer records it from `docs/demo_script.md`.
- **Hours in `AI_USAGE.md`:** the developer fills them in. The AI does not estimate them.
- **Ollama eval not re-run:** memory is tight, and the decision was not to pull a larger model. Run 2 is the recorded result.
- **Hosted-LLM comparison (Groq/Gemini):** deferred and not approved. It conflicts with the locked LLM decision in CLAUDE.md §1/§11.
- **Stretch items 2–4 not started:** calibration and counterfactuals, pipeline caching, and CI / swipe / hosted demo.
