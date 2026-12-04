# Label counts (strict IOCG + sensitivity)

Rule: `Principal deposit group == "Iron oxide copper-gold"` (Appendix C DG 801), from `configs/deposit_classes.yaml`. `sensitivity_only` = deposits with IOCG only in a secondary classification column (never used for headline metrics). Row 6 `sensitivity_only` = extra cells added by the sensitivity set.

| step | all_deposits | strict_iocg | sensitivity_only |
|---|---|---|---|
| 1. Appendix A rows | 1094 | 43 | 4 |
| 2. with coordinates | 1069 | 43 | 4 |
| 3. inside brief study-area bbox (130.25-142.12E, 13.11-22.55S) | 178 | 29 | 4 |
| 4. inside GA raster footprint (grid extent) | 113 | 28 | 4 |
| 5. snapped to a valid 2 km cell | 113 | 28 | 4 |
| 6. unique positive cells (de-duplicated per cell) |  | 25 | 4 |

## Deposits dropped at a step (class-relevant only)

| step | deposit | source_row | set | lon | lat |
|---|---|---|---|---|---|
| 3. inside brief study-area bbox (130.25-142.12E, 13.11-22.55S) | Kaiser Bill | 917 | strict | 144.0354 | -18.5282 |
| 3. inside brief study-area bbox (130.25-142.12E, 13.11-22.55S) | Copper Blow | 919 | strict | 141.5063 | -32.1299 |
| 3. inside brief study-area bbox (130.25-142.12E, 13.11-22.55S) | Einasleigh - big orebody | 923 | strict | 144.0999 | -18.5074 |
| 3. inside brief study-area bbox (130.25-142.12E, 13.11-22.55S) | Alford | 924 | strict | 137.742842 | -33.87606 |
| 3. inside brief study-area bbox (130.25-142.12E, 13.11-22.55S) | Carrapateena | 925 | strict | 137.4984 | -31.2175 |
| 3. inside brief study-area bbox (130.25-142.12E, 13.11-22.55S) | Hillside | 926 | strict | 137.87 | -34.54 |
| 3. inside brief study-area bbox (130.25-142.12E, 13.11-22.55S) | Khamsin | 927 | strict | 137.406146 | -31.181826 |
| 3. inside brief study-area bbox (130.25-142.12E, 13.11-22.55S) | Manxman B | 928 | strict | 135.431093 | -29.63365 |
| 3. inside brief study-area bbox (130.25-142.12E, 13.11-22.55S) | Mawson | 929 | strict | 136.445185 | -32.75572 |
| 3. inside brief study-area bbox (130.25-142.12E, 13.11-22.55S) | Olympic Dam | 930 | strict | 136.87 | -30.44 |
| 3. inside brief study-area bbox (130.25-142.12E, 13.11-22.55S) | Prominent Hill | 931 | strict | 135.58 | -29.72 |
| 3. inside brief study-area bbox (130.25-142.12E, 13.11-22.55S) | Torrens | 932 | strict | 137.652617 | -30.7804 |
| 3. inside brief study-area bbox (130.25-142.12E, 13.11-22.55S) | Vulcan | 933 | strict | 137.725761 | -34.01834 |
| 3. inside brief study-area bbox (130.25-142.12E, 13.11-22.55S) | Johnnies Reward | 942 | strict | 134.216 | -23.142 |
| 4. inside GA raster footprint (grid extent) | Osborne | 948 | strict | 140.5736 | -22.0939 |

## Cells holding more than one strict deposit (3)

| cell_id | n_deposits | deposits |
|---|---|---|
| c_290_68 | 2 | Gecko; Goanna |
| c_305_76 | 2 | Eldorado; Juno |
| c_421_396 | 2 | SWAN; Mount Elliott (including Corbould and Corbould West) |

## Strict positive cells

| cell_id | n_deposits | deposits |
|---|---|---|
| c_290_55 | 1 | Warrego |
| c_290_66 | 1 | Orlando |
| c_290_68 | 2 | Gecko; Goanna |
| c_292_61 | 1 | White Devil |
| c_297_67 | 1 | Ivanhoe |
| c_299_82 | 1 | Mauretania |
| c_301_72 | 1 | TC8 |
| c_302_69 | 1 | Chariot/Malbec West |
| c_303_75 | 1 | Argo |
| c_303_78 | 1 | West Peko |
| c_304_79 | 1 | Peko |
| c_304_81 | 1 | Golden Forty |
| c_305_76 | 2 | Eldorado; Juno |
| c_319_32 | 1 | Explorer 142 |
| c_321_46 | 1 | Rover 1 |
| c_346_382 | 1 | Roseby (including Belford, Blackard, Caroline, Charlie Brown, Great Southern, Ivy Ann, Lady Clayre, Legend, Little Eva, Longamundi, Scanlan and Turkey Creek) |
| c_360_411 | 1 | Ernest Henry |
| c_361_415 | 1 | E1 |
| c_371_409 | 1 | Monakoff |
| c_372_392 | 1 | Rocklands |
| c_375_400 | 1 | Great Australia |
| c_390_423 | 1 | Eloise |
| c_392_371 | 1 | Kalman |
| c_421_396 | 2 | SWAN; Mount Elliott (including Corbould and Corbould West) |
| c_429_395 | 1 | Starra (including Starra 222, Starra 244, Starra 251, Starra 257 and Starra 276) |
