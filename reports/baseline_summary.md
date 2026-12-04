# Baseline summary (label-free, a-priori)

S = 100 * prod c_i^(w_i/sum w), equal weights; c_i = fuzzy OR of criterion scores (criterion = max of sub-classes); components clipped to [0.01, 1]. Relative ranking, not probability.

Cells: 191,718. Exact log decomposition max |error| = 0.00e+00.

Score quantiles: p50=19.25, p80=28.58, p90=33.45, p95=65.06, p99=98.35; max=100.00.

| component | mean | frac_cells_at_epsilon_floor | mean_deduction_share |
|---|---|---|---|
| source | 0.5717 | 0.2064 | 0.1629 |
| energy | 0.5365 | 0.0136 | 0.1575 |
| pathway | 0.7761 | 0.0 | 0.0517 |
| deposition | 0.1037 | 0.8682 | 0.6196 |

## Diagnostic points (sea vs land, see reports/sea_boundary_probe.md)

| point | type | cell_id | score | percentile | source | energy | pathway | deposition |
|---|---|---|---|---|---|---|---|---|
| gulf_central | sea | c_81_311 | 22.64 | 63.8 | 1.0 | 0.271 | 0.97 | 0.01 |
| gulf_south | sea | c_139_361 | 20.25 | 54.0 | 1.0 | 0.168 | 1.0 | 0.01 |
| gulf_west | sea | c_50_231 | 25.29 | 74.9 | 1.0 | 0.409 | 1.0 | 0.01 |
| tennant_creek | land | c_302_74 | 85.07 | 97.9 | 1.0 | 1.0 | 1.0 | 0.524 |
| mount_isa | land | c_372_347 | 75.96 | 96.9 | 0.333 | 1.0 | 1.0 | 1.0 |
| cloncurry | land | c_374_399 | 44.37 | 91.3 | 1.0 | 0.336 | 1.0 | 0.115 |
