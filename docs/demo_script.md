# Demo video script (target 4:45, hard limit 5:00)

The script matches the UI at commit `cbd0f15`. Every number quoted is a live value for the current artefacts, as shown in `reports/figures/phase7/ui_*.png` and the eval transcripts. If you rebuild, re-check them against the screen; never read out a number the screen does not show.

**How each flow was verified:**
- **Headless Chrome on the Docker stack** (Phase 7): the overview, target 1 at zoom 11, Q1 and Q8.
- **Vitest** (`App.test.tsx`):
  - picking a cell while on "Ask analyst" keeps that tab;
  - a citation jumps to "Explain" and "Back to answer" returns to the kept answer;
  - the side panel collapses;
  - the legend hides but keeps its keys.

**How numbers appear:** the Explain tab shows percentiles rounded down (`p91`), while analyst answers quote one decimal (`91.3`). Read whichever is on screen.

## Pre-flight (not recorded)
1. Build the artefacts once with `docker run --rm -v "${PWD}:/app" geomine-pipeline python scripts/run_all.py`.
2. Start the stack with `docker compose up --build`.
   - If port 8080 is taken, use `$env:UI_PORT="8081"` and record against `http://localhost:8081`.
   - Keep `LLM_PROVIDER=deterministic` (default) for instant answers. Mention Ollama verbally, since `qwen2.5:1.5b` takes 2–60 s per answer.
3. Browser window 1440×900 (1280×800 also works). Open `http://localhost:8080/#6/-18.6/137.1` (whole region).
   - The left panel opens on **Targets** and the right panel on **Explain**.
4. Have `REPORT.md` §3 (validation table and success-rate curves) open in a second tab.

## Shot list

| Time | Screen | Action | Say (approximately) |
|---|---|---|---|
| 0:00–0:25 | Whole-region map | Pause on the map and the floating legend (top left) | "GeoMine ranks 2 km cells across Tennant Creek – Mount Isa for IOCG potential, from two GA datasets. The legend says it first: **relative ranking, not probability**." |
| 0:25–1:05 | Left panel, **Layers** tab | Switch score → source → energy → pathway → deposition → back to score. Tick **Coverage / confidence**, then click **Hide** on the legend: the confidence key stays. Untick it, click **Show**. | "The score is a label-free mineral-system baseline: an equal-weight geometric mean of four components. Deposition is the bottleneck: most cells have no mapped trap evidence. The confidence overlay shows where the score rests on coarse geophysics or missing layers. Hiding the legend never hides the coverage key." |
| 1:05–1:40 | Map, `#9/-20.70/140.50` | Click the Cloncurry cell; the **Explain** tab fills | "Cloncurry: score **44.4**, **p91**. The ruler shows where that sits in the region, in the map's own colours. The drivers are layers tagged by component: deposition and energy limit it, and S6, the AusLAMP mantle conductor, supports it. GA's values are shown read-only, never used in scoring." |
| 1:40–2:00 | Map, `#9/-19.65/134.19` | Click the Tennant Creek cell | "Tennant Creek: **85.1**, **p97**. The largest contributor is **T1a**, Fe-rich units, in the deposition component, which is also acceptance question 5." |
| 2:00–2:35 | Left panel, **Targets** tab | Min. km from known = 10, **Update**. Click target 1, then target 6. Optionally click **‹** to collapse the panel and show the wider map, then **›** to bring it back. | "Top targets at least 10 km from any known deposit, 20 km apart. Distance is a post-hoc filter, never a feature. Most cluster in the Tennant Creek belt, because the Fe-rich unit counts in two components. I show that rather than hide it." |
| 2:35–3:15 | `REPORT.md` §3 tab | Point at the capture@10 column and the curves | "Validation is 50 km spatial block CV with a 10 km buffer, testing 25 positive cells with bootstrap CIs. Capture at 10 % of the area: baseline 0.72, Model A 0.80, Model B 0.76, but **none is significantly better than the baseline**. Model A fails cross-district transfer because S6 acts as a district label. GA's maps are an optimistic reference, since they were built knowing the deposits." |
| 3:15–3:45 | Right panel, **Ask analyst** tab | Chip **Q1**. Click its cited cell (`cell c_374_399`): the map flies there and the panel jumps to **Explain**. Click **Back to answer**. | "The analyst calls the same API tools, and every number in the answer is checked against the tool outputs: see the **grounded** badge and the tool trace. A citation opens that cell's explanation, and 'Back to answer' returns to the answer unchanged." |
| 3:45–4:10 | Stay on **Ask analyst**; map `#10/-19.81/138.61` | Click the centre cell (`c_319_304`). The panel stays on Ask and "This cell" updates. Chip **Q8**. | "Picking a cell keeps me in the analyst. Is this high score reliable? Score 76.0, percentile 96.9, but confidence is **low**: S6, D3 and P4 are coarse geophysics, so the analyst lowers confidence and names the thin layers." |
| 4:10–4:30 | **Ask analyst** | Chip **Q10**, then **Q6** | "It refuses to give a probability and explains that the score is a relative ranking. It also says plainly there is no drilling data, instead of guessing. These go through the policy guard and never reach an LLM." |
| 4:30–4:45 | Map, wide view | – | "Limitations: 25 deposit cells in two districts, deposition unmapped under cover, and a small local LLM that mostly falls back to the deterministic answer. Its eval is in `eval/`. Data: Geoscience Australia, CC BY 4.0, credited in the footer." |

## Fallbacks during recording
- **Basemap tiles fail to load:** a banner appears and the overlays still work. Carry on.
- **An Ask answer shows `fallback_used`:** this is expected in Ollama mode. Say so; it is the guardrail working.
- **The legend covers the area you want to show:** click **Hide**. The ranking note and any active coverage or uncertainty key stay visible.
