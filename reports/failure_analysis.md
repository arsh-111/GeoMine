# Failure analysis: known IOCG cells ranking low out-of-fold

A positive cell fails if its within-fold percentile is < 80 for Model A or the baseline (out-of-fold, spatial CV). 9 of 25 positive cells fail. Reasons are generated from the cell's own data (component floors, missing layers, edge coverage, training positives in the same district); they describe the data, not the geology of the deposit.

## Failing cells

| cell_id | deposits | fold | pct_A | pct_B | pct_baseline | sou | ene | pat | dep | train_pos_district | mapped_binary | reasons |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| c_319_32 | Explorer 142 | 3 | 3.1 | 87.1 | 88.1 | 1.0 | 1.0 | 1.0 | 0.01 | 13 | S3b, D1a, D2b, D2c, P1 | Model A only: its learned weights penalise this cell's layer combination while the a-priori baseline ranks it high (see S6 district signature in validation.md); no mapped deposition evidence in the cell (component at floor) |
| c_302_69 | Chariot/Malbec West | 4 | 5.3 | 93.6 | 92.7 | 1.0 | 1.0 | 1.0 | 0.15 | 12 | S2, S3a, S4, S5, D1b, D1c, D2a, P1, P2a, T1a | Model A only: its learned weights penalise this cell's layer combination while the a-priori baseline ranks it high (see S6 district signature in validation.md); weak deposition evidence (<0.2) |
| c_301_72 | TC8 | 4 | 6.5 | 93.7 | 93.1 | 1.0 | 1.0 | 1.0 | 0.17 | 12 | S2, S4, S5, D1b, D1c, D2a, P1, P2a, T1a | Model A only: its learned weights penalise this cell's layer combination while the a-priori baseline ranks it high (see S6 district signature in validation.md); weak deposition evidence (<0.2) |
| c_321_46 | Rover 1 | 3 | 11.8 | 92.6 | 78.7 | 1.0 | 1.0 | 0.51 | 0.01 | 13 | S2, S3b, D1a, D2b, D2c, P1 | no mapped deposition evidence in the cell (component at floor) |
| c_392_371 | Kalman | 2 | 70.5 | 77.8 | 61.3 | 1.0 | 0.32 | 0.45 | 0.01 | 5 | none | no mapped deposition evidence in the cell (component at floor) |
| c_346_382 | Roseby (including Belford, Blackard, Car | 2 | 92.0 | 85.7 | 75.7 | 1.0 | 0.34 | 1.0 | 0.01 | 5 | P2a | no mapped deposition evidence in the cell (component at floor) |
| c_390_423 | Eloise | 3 | 92.2 | 79.3 | 71.1 | 1.0 | 0.33 | 1.0 | 0.01 | 7 | P2a | no mapped deposition evidence in the cell (component at floor) |
| c_421_396 | SWAN; Mount Elliott (including Corbould  | 3 | 95.7 | 75.2 | 65.0 | 1.0 | 0.27 | 1.0 | 0.01 | 7 | P2a | no mapped deposition evidence in the cell (component at floor) |
| c_429_395 | Starra (including Starra 222, Starra 244 | 4 | 96.8 | 66.5 | 54.7 | 1.0 | 0.27 | 1.0 | 0.01 | 8 | P2a | no mapped deposition evidence in the cell (component at floor); edge cell (68% inside data footprint) |

## All positive cells

| cell_id | deposits | fold | pct_A | pct_B | pct_baseline | sou | ene | pat | dep | train_pos_district | mapped_binary | failed |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| c_319_32 | Explorer 142 | 3 | 3.1 | 87.1 | 88.1 | 1.0 | 1.0 | 1.0 | 0.01 | 13 | S3b, D1a, D2b, D2c, P1 | True |
| c_302_69 | Chariot/Malbec West | 4 | 5.3 | 93.6 | 92.7 | 1.0 | 1.0 | 1.0 | 0.15 | 12 | S2, S3a, S4, S5, D1b, D1c, D2a, P1, P2a, T1a | True |
| c_301_72 | TC8 | 4 | 6.5 | 93.7 | 93.1 | 1.0 | 1.0 | 1.0 | 0.17 | 12 | S2, S4, S5, D1b, D1c, D2a, P1, P2a, T1a | True |
| c_321_46 | Rover 1 | 3 | 11.8 | 92.6 | 78.7 | 1.0 | 1.0 | 0.51 | 0.01 | 13 | S2, S3b, D1a, D2b, D2c, P1 | True |
| c_392_371 | Kalman | 2 | 70.5 | 77.8 | 61.3 | 1.0 | 0.32 | 0.45 | 0.01 | 5 | none | True |
| c_346_382 | Roseby (including Belford, Blackard, Car | 2 | 92.0 | 85.7 | 75.7 | 1.0 | 0.34 | 1.0 | 0.01 | 5 | P2a | True |
| c_390_423 | Eloise | 3 | 92.2 | 79.3 | 71.1 | 1.0 | 0.33 | 1.0 | 0.01 | 7 | P2a | True |
| c_421_396 | SWAN; Mount Elliott (including Corbould  | 3 | 95.7 | 75.2 | 65.0 | 1.0 | 0.27 | 1.0 | 0.01 | 7 | P2a | True |
| c_429_395 | Starra (including Starra 222, Starra 244 | 4 | 96.8 | 66.5 | 54.7 | 1.0 | 0.27 | 1.0 | 0.01 | 8 | P2a | True |
| c_375_400 | Great Australia | 3 | 97.7 | 96.9 | 96.2 | 1.0 | 0.34 | 1.0 | 0.49 | 7 | P2a, T1b1, T1b2, T1b3 | False |
| c_372_392 | Rocklands | 4 | 98.3 | 94.8 | 94.9 | 1.0 | 0.34 | 1.0 | 1.0 | 8 | P2a, T1b1 | False |
| c_361_415 | E1 | 2 | 98.6 | 97.6 | 96.8 | 1.0 | 0.33 | 1.0 | 1.0 | 5 | P2a, T1b1, T2 | False |
| c_371_409 | Monakoff | 2 | 99.3 | 98.0 | 97.6 | 1.0 | 0.34 | 1.0 | 1.0 | 5 | P2a, T1b1 | False |
| c_360_411 | Ernest Henry | 2 | 99.3 | 98.0 | 97.6 | 1.0 | 0.34 | 1.0 | 1.0 | 5 | P2a, T1b1 | False |
| c_297_67 | Ivanhoe | 0 | 99.5 | 99.7 | 99.7 | 1.0 | 1.0 | 1.0 | 1.0 | 10 | S2, S4, S5, D1a, D1b, D1c, D2a, D2c, P1, P2a, T1a | False |
| c_303_75 | Argo | 1 | 99.6 | 99.4 | 99.4 | 1.0 | 1.0 | 1.0 | 1.0 | 10 | S2, S4, S5, D1b, D1c, D2a, D2c, D2d, P1, P2a, T1a, T1b4 | False |
| c_305_76 | Eldorado; Juno | 1 | 99.6 | 99.4 | 99.4 | 1.0 | 1.0 | 1.0 | 1.0 | 10 | S2, S4, S5, D1b, D1c, D2c, D2d, P1, P2a, T1a, T1b3, T1b4 | False |
| c_290_55 | Warrego | 0 | 99.7 | 99.7 | 99.7 | 1.0 | 1.0 | 1.0 | 1.0 | 10 | S2, S4, S5, D1b, D1c, D2c, P1, P2a, T1a, T1b3 | False |
| c_304_79 | Peko | 1 | 99.8 | 99.4 | 99.4 | 1.0 | 1.0 | 1.0 | 1.0 | 10 | S2, S4, S5, D1b, D1c, D2c, D2d, P1, P2a, T1a, T1b2, T1b3 | False |
| c_292_61 | White Devil | 0 | 99.8 | 99.7 | 99.7 | 1.0 | 1.0 | 1.0 | 1.0 | 10 | S2, S4, S5, D1b, D1c, D2c, P2a, T1a | False |
| c_303_78 | West Peko | 1 | 99.9 | 99.4 | 99.4 | 1.0 | 1.0 | 1.0 | 1.0 | 10 | S2, S4, S5, D1b, D1c, D2c, D2d, P1, P2a, T1a, T1b3, T1b4 | False |
| c_290_66 | Orlando | 0 | 100.0 | 99.7 | 99.7 | 1.0 | 1.0 | 1.0 | 1.0 | 10 | S2, S4, S5, D1a, D1c, D2c, P2a, T1a, T1b3 | False |
| c_290_68 | Gecko; Goanna | 0 | 100.0 | 99.7 | 99.7 | 1.0 | 1.0 | 1.0 | 1.0 | 10 | S2, S4, S5, D1a, D1c, D2c, P1, P2a, T1a, T1b4 | False |
| c_299_82 | Mauretania | 4 | 100.0 | 98.7 | 99.2 | 1.0 | 1.0 | 1.0 | 1.0 | 12 | S2, S4, S5, D1b, D1c, D2c, P1, P2a, T1a | False |
| c_304_81 | Golden Forty | 1 | 100.0 | 99.4 | 99.4 | 1.0 | 1.0 | 1.0 | 1.0 | 10 | S2, S4, S5, D1b, D1c, D2c, D2d, P1, P2a, T1a, T1b3, T1b4 | False |
