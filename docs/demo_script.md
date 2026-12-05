# Demo video script (target 4:45, hard limit 5:00)

Every step below uses flows already verified in the built Docker UI (Phases 5–6). The numbers quoted are the live values for the current artefacts. If you rebuild, re-check them against the screen; never read out a number the screen does not show.

## Pre-flight (not recorded)
1. Build the artefacts once with `docker run --rm -v "${PWD}:/app" geomine-pipeline python scripts/run_all.py`.
2. Start the stack with `docker compose up --build`.
   - If port 8080 is taken, use `$env:UI_PORT="8081"` and record against `http://localhost:8081`.
   - Keep `LLM_PROVIDER=deterministic` (default) for instant answers. Mention Ollama verbally, since `qwen2.5:1.5b` takes 2–60 s per answer.
3. Browser at 1500×950 or larger. Open `http://localhost:8080/#6/-18.6/137.1` (whole region).
4. Have `REPORT.md` §3 (validation table and success-rate curves) open in a second tab.

## Shot list

| Time | Screen | Action | Say (approximately) |
|---|---|---|---|
| 0:00–0:25 | Whole-region map | Pause on the score overlay and legend | "GeoMine ranks 2 km cells across Tennant Creek – Mount Isa for IOCG potential, from two GA datasets. The colour is a **relative ranking, not a probability**: the legend says so." |
| 0:25–1:05 | Layer controls | Switch score → source → energy → pathway → deposition → back to score. Toggle the **confidence** overlay on, then off. | "The score is a label-free mineral-system baseline: an equal-weight geometric mean of four components. Deposition is the bottleneck: most cells have no mapped trap evidence. The confidence overlay shows where the score rests on coarse geophysics or missing layers. Coverage is never hidden." |
| 1:05–1:45 | Click near Cloncurry (`#9/-20.70/140.50`) | Explain panel opens | "Cloncurry: score **44.4**, regional percentile **91.3**. The drivers are layer-level and tagged by component: deposition and energy limit it, and S6, the AusLAMP mantle conductor, supports it. The panel also shows the GA reference values, Model A and B percentiles, and model versions." |
| 1:45–2:10 | Click near Tennant Creek (`#9/-19.65/134.19`) | Explain panel | "Tennant Creek: **85.1**, p97.9. The largest contributor is **T1a**, Fe-rich units, in the deposition component, which is also acceptance question 5." |
| 2:10–2:45 | Targets list | Set min distance to 10 km, click target 1, then target 6 | "Top targets at least 10 km from any known deposit, 20 km apart. Distance to deposits is a post-hoc filter, never a feature. Most cluster in the Tennant Creek belt. That is a consequence of the Fe-rich unit counting in two components, and I show it rather than hide it." |
| 2:45–3:25 | `REPORT.md` §3 tab | Point at the capture@10 column and the curves | "Validation is 50 km spatial block CV with a 10 km buffer. 25 positive cells are tested, with bootstrap CIs. Capture at 10 % of the area: baseline 0.72, Model A 0.80, Model B 0.76, but **none is significantly better than the baseline**. Model A fails cross-district transfer because S6 acts as a district label. GA's maps are an optimistic reference, since they were built knowing the deposits." |
| 3:25–3:50 | Ask panel | Chip **Q1** | "The analyst calls the same API tools. Every number in the answer is checked against the tool outputs: see the **grounded** badge, the tool trace and the citations." |
| 3:50–4:10 | Ask panel | Click a cell such as `#10/-19.81/138.61` (cell `c_319_304`), then chip **Q8** | "Is this high score reliable? Score 76.0 at p96.9, but confidence is **low**: S6, D3 and P4 are coarse geophysics, so the analyst lowers confidence and names the thin layers." |
| 4:10–4:30 | Ask panel | Chip **Q10**, then **Q6** | "It refuses to give a probability and explains that the score is a relative ranking. It also says plainly there is no drilling data, instead of guessing. These go through the policy guard and never reach an LLM." |
| 4:30–4:45 | Map, wide view | – | "Limitations: 25 deposit cells in two districts, deposition unmapped under cover, and a small local LLM that mostly falls back to the deterministic answer. Its eval is in `eval/`. Data: Geoscience Australia, CC BY 4.0." |

## Fallbacks during recording
- **Basemap tiles fail to load:** a banner appears and the overlays still work. Carry on.
- **An Ask answer shows `fallback_used`:** this is expected in Ollama mode. Say so; it is the guardrail working.
