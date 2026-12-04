# Layer audit (CLAUDE.md rule 6)

86 inventoried layers classified, each exactly once (config: `configs/features.yaml`).

| decision | container | n |
|---|---|---|
| baseline_only | IOCG_Prospectivity.gdb | 10 |
| excluded | IOCG_Input_Data.gdb | 1 |
| excluded | IOCG_Input_Data.zip | 32 |
| excluded | IOCG_Prospectivity.gdb | 1 |
| excluded | IOCG_Prospectivity.zip | 11 |
| feature | IOCG_Input_Data.gdb | 31 |

## Features (canonical: IOCG_Input_Data.gdb) with GA criteria metadata (metadata only, not weights)

| layer | component | kind | source data | GA imp/app/conf/final | in GA coverage model | thin | missing rule |
|---|---|---|---|---|---|---|---|
| S1b_norm_int | source | binary | Solid Geology | 0.8/0.4/0.8/0.256 | N |  |  |
| S2_norm_int | source | binary | Solid Geology | 0.8/0.4/0.6/0.192 | N |  |  |
| S3a_norm_int | source | binary | Solid Geology | 0.8/0.6/0.8/0.384 | N |  |  |
| S3b_norm_int | source | binary | Solid Geology | 0.8/0.2/0.8/0.128 | N |  |  |
| S4_norm_int | source | binary | Solid Geology | 0.6/0.7/0.8/0.336 | N |  |  |
| S5_norm_int | source | binary | Solid Geology | 0.9/0.5/0.7/0.315 | N |  |  |
| S6_norm_int | source | ordinal | AusLAMP (mantle) | 0.5/0.3/0.7/0.105 | Y | coarse_geophysics |  |
| D1a_norm_int | energy | binary | Solid Geology | 0.8/0.6/0.4/0.192 | N | low_ga_confidence |  |
| D1b_norm_int | energy | binary | Solid Geology | 0.8/0.4/0.4/0.128 | N | low_ga_confidence |  |
| D1c_norm_int | energy | binary | Solid Geology | 0.8/0.2/0.4/0.064 | N | low_ga_confidence |  |
| D2a_norm_int | energy | binary | Solid Geology | 0.8/0.6/0.8/0.384 | N |  |  |
| D2b_norm_int | energy | binary | Solid Geology | 0.8/0.2/0.8/0.128 | N |  |  |
| D2c_norm_int | energy | binary | Solid Geology | 0.8/0.4/0.8/0.256 | N |  |  |
| D2d_norm_int | energy | binary | Solid Geology | 0.8/0.1/0.8/0.064 | N |  |  |
| D3_norm_int | energy | continuous | AusREM (crust) | 0.5/0.3/0.4/0.06 | Y | coarse_geophysics,low_ga_confidence | zero_is_missing |
| P1_norm_int | pathway | binary | Solid Geology | 0.8/0.7/0.5/0.28 | N |  |  |
| P2a_norm_int | pathway | binary | Major Crustal Boundaries | 1/0.8/0.4/0.32 | Y | low_ga_confidence |  |
| P2b_norm_int | pathway | binary | Major Crustal Boundaries | 1/0.3/0.4/0.12 | Y | low_ga_confidence |  |
| P3_norm_int | pathway | continuous | AusREM (mantle) | 0.8/0.4/0.5/0.16 | Y | coarse_geophysics | zero_is_missing |
| P4_norm_int | pathway | ordinal | AusLAMP (crust) | 0.5/0.3/0.7/0.105 | Y | coarse_geophysics |  |
| T1a_norm_int | deposition | binary | Solid Geology | 0.5/0.4/0.6/0.12 | N |  |  |
| T1b1_norm_int | deposition | binary | Magnetite/Hematite inversions | 1/0.6/0.5/0.3 | Y |  |  |
| T1b2_norm_int | deposition | binary | Magnetite/Hematite inversions | 1/0.5/0.5/0.25 | Y |  |  |
| T1b3_norm_int | deposition | binary | Magnetite/Hematite inversions | 1/0.4/0.5/0.2 | Y |  |  |
| T1b4_norm_int | deposition | binary | Magnetite/Hematite inversions | 1/0.3/0.5/0.15 | Y |  |  |
| T1c1_norm_int | deposition | binary | Magnetite/Hematite inversions | 1/0.8/0.5/0.4 | Y |  |  |
| T1c2_norm_int | deposition | binary | Magnetite/Hematite inversions | 1/0.7/0.5/0.35 | Y |  |  |
| T1c3_norm_int | deposition | binary | Magnetite/Hematite inversions | 1/0.6/0.5/0.3 | Y |  |  |
| T1c4_norm_int | deposition | binary | Magnetite/Hematite inversions | 1/0.5/0.5/0.25 | Y |  |  |
| T2_norm_int | deposition | binary | Magnetite/Hematite inversions | 1/0.9/0.5/0.45 | Y |  |  |
| T3_norm_int | deposition | binary | Solid Geology | 0.9/0.7/0.5/0.315 | N |  |  |

## Baseline-only and excluded

| container | name | decision | reason |
|---|---|---|---|
| IOCG_Input_Data.gdb | Blank_raster | excluded | constant value 1 everywhere (template raster, no information) |
| IOCG_Prospectivity.gdb | TISA_Investigation_Area | excluded | unreadable (Esri CDF compression); readable shapefile copy exists in IOCG_Prospectivity.zip |
| IOCG_Prospectivity.gdb | IOCG_Final | baseline_only | GA potential map (comprehensive, final) |
| IOCG_Prospectivity.gdb | IOCG_Final_S_norm | baseline_only | GA potential map (comprehensive, source) |
| IOCG_Prospectivity.gdb | IOCG_Final_D_norm | baseline_only | GA potential map (comprehensive, energy) |
| IOCG_Prospectivity.gdb | IOCG_Final_P_norm | baseline_only | GA potential map (comprehensive, pathway) |
| IOCG_Prospectivity.gdb | IOCG_Final_T_norm | baseline_only | GA potential map (comprehensive, deposition) |
| IOCG_Prospectivity.gdb | IOCG_C | baseline_only | GA potential map (coverage, final) |
| IOCG_Prospectivity.gdb | IOCG_C_S_norm | baseline_only | GA potential map (coverage, source) |
| IOCG_Prospectivity.gdb | IOCG_C_D_norm | baseline_only | GA potential map (coverage, energy) |
| IOCG_Prospectivity.gdb | IOCG_C_P_norm | baseline_only | GA potential map (coverage, pathway) |
| IOCG_Prospectivity.gdb | IOCG_C_T_norm | baseline_only | GA potential map (coverage, deposition) |
| IOCG_Input_Data.zip | Blank_raster | excluded | GeoTIFF re-export of the gdb rasters (1 px larger, origin offset ~0.0001 deg); gdb is canonical |
| IOCG_Input_Data.zip | D1a_norm_int | excluded | GeoTIFF re-export of the gdb rasters (1 px larger, origin offset ~0.0001 deg); gdb is canonical |
| IOCG_Input_Data.zip | D1b_norm_int | excluded | GeoTIFF re-export of the gdb rasters (1 px larger, origin offset ~0.0001 deg); gdb is canonical |
| IOCG_Input_Data.zip | D1c_norm_int | excluded | GeoTIFF re-export of the gdb rasters (1 px larger, origin offset ~0.0001 deg); gdb is canonical |
| IOCG_Input_Data.zip | D2a_norm_int | excluded | GeoTIFF re-export of the gdb rasters (1 px larger, origin offset ~0.0001 deg); gdb is canonical |
| IOCG_Input_Data.zip | D2b_norm_int | excluded | GeoTIFF re-export of the gdb rasters (1 px larger, origin offset ~0.0001 deg); gdb is canonical |
| IOCG_Input_Data.zip | D2c_norm_int | excluded | GeoTIFF re-export of the gdb rasters (1 px larger, origin offset ~0.0001 deg); gdb is canonical |
| IOCG_Input_Data.zip | D2d_norm_int | excluded | GeoTIFF re-export of the gdb rasters (1 px larger, origin offset ~0.0001 deg); gdb is canonical |
| IOCG_Input_Data.zip | D3_norm_int | excluded | GeoTIFF re-export of the gdb rasters (1 px larger, origin offset ~0.0001 deg); gdb is canonical |
| IOCG_Input_Data.zip | P1_norm_int | excluded | GeoTIFF re-export of the gdb rasters (1 px larger, origin offset ~0.0001 deg); gdb is canonical |
| IOCG_Input_Data.zip | P2a_norm_int | excluded | GeoTIFF re-export of the gdb rasters (1 px larger, origin offset ~0.0001 deg); gdb is canonical |
| IOCG_Input_Data.zip | P2b_norm_int | excluded | GeoTIFF re-export of the gdb rasters (1 px larger, origin offset ~0.0001 deg); gdb is canonical |
| IOCG_Input_Data.zip | P3_norm_int | excluded | GeoTIFF re-export of the gdb rasters (1 px larger, origin offset ~0.0001 deg); gdb is canonical |
| IOCG_Input_Data.zip | P4_norm_int | excluded | GeoTIFF re-export of the gdb rasters (1 px larger, origin offset ~0.0001 deg); gdb is canonical |
| IOCG_Input_Data.zip | S1b_norm_int | excluded | GeoTIFF re-export of the gdb rasters (1 px larger, origin offset ~0.0001 deg); gdb is canonical |
| IOCG_Input_Data.zip | S2_norm_int | excluded | GeoTIFF re-export of the gdb rasters (1 px larger, origin offset ~0.0001 deg); gdb is canonical |
| IOCG_Input_Data.zip | S3a_norm_int | excluded | GeoTIFF re-export of the gdb rasters (1 px larger, origin offset ~0.0001 deg); gdb is canonical |
| IOCG_Input_Data.zip | S3b_norm_int | excluded | GeoTIFF re-export of the gdb rasters (1 px larger, origin offset ~0.0001 deg); gdb is canonical |
| IOCG_Input_Data.zip | S4_norm_int | excluded | GeoTIFF re-export of the gdb rasters (1 px larger, origin offset ~0.0001 deg); gdb is canonical |
| IOCG_Input_Data.zip | S5_norm_int | excluded | GeoTIFF re-export of the gdb rasters (1 px larger, origin offset ~0.0001 deg); gdb is canonical |
| IOCG_Input_Data.zip | S6_norm_int | excluded | GeoTIFF re-export of the gdb rasters (1 px larger, origin offset ~0.0001 deg); gdb is canonical |
| IOCG_Input_Data.zip | T1a_norm_int | excluded | GeoTIFF re-export of the gdb rasters (1 px larger, origin offset ~0.0001 deg); gdb is canonical |
| IOCG_Input_Data.zip | T1b1_norm_int | excluded | GeoTIFF re-export of the gdb rasters (1 px larger, origin offset ~0.0001 deg); gdb is canonical |
| IOCG_Input_Data.zip | T1b2_norm_int | excluded | GeoTIFF re-export of the gdb rasters (1 px larger, origin offset ~0.0001 deg); gdb is canonical |
| IOCG_Input_Data.zip | T1b3_norm_int | excluded | GeoTIFF re-export of the gdb rasters (1 px larger, origin offset ~0.0001 deg); gdb is canonical |
| IOCG_Input_Data.zip | T1b4_norm_int | excluded | GeoTIFF re-export of the gdb rasters (1 px larger, origin offset ~0.0001 deg); gdb is canonical |
| IOCG_Input_Data.zip | T1c1_norm_int | excluded | GeoTIFF re-export of the gdb rasters (1 px larger, origin offset ~0.0001 deg); gdb is canonical |
| IOCG_Input_Data.zip | T1c2_norm_int | excluded | GeoTIFF re-export of the gdb rasters (1 px larger, origin offset ~0.0001 deg); gdb is canonical |
| IOCG_Input_Data.zip | T1c3_norm_int | excluded | GeoTIFF re-export of the gdb rasters (1 px larger, origin offset ~0.0001 deg); gdb is canonical |
| IOCG_Input_Data.zip | T1c4_norm_int | excluded | GeoTIFF re-export of the gdb rasters (1 px larger, origin offset ~0.0001 deg); gdb is canonical |
| IOCG_Input_Data.zip | T2_norm_int | excluded | GeoTIFF re-export of the gdb rasters (1 px larger, origin offset ~0.0001 deg); gdb is canonical |
| IOCG_Input_Data.zip | T3_norm_int | excluded | GeoTIFF re-export of the gdb rasters (1 px larger, origin offset ~0.0001 deg); gdb is canonical |
| IOCG_Prospectivity.zip | IOCG_C | excluded | GeoTIFF re-export of the gdb GA potential rasters; gdb is canonical (also GA potential -> never a feature) |
| IOCG_Prospectivity.zip | IOCG_C_D_norm | excluded | GeoTIFF re-export of the gdb GA potential rasters; gdb is canonical (also GA potential -> never a feature) |
| IOCG_Prospectivity.zip | IOCG_C_P_norm | excluded | GeoTIFF re-export of the gdb GA potential rasters; gdb is canonical (also GA potential -> never a feature) |
| IOCG_Prospectivity.zip | IOCG_C_S_norm | excluded | GeoTIFF re-export of the gdb GA potential rasters; gdb is canonical (also GA potential -> never a feature) |
| IOCG_Prospectivity.zip | IOCG_C_T_norm | excluded | GeoTIFF re-export of the gdb GA potential rasters; gdb is canonical (also GA potential -> never a feature) |
| IOCG_Prospectivity.zip | IOCG_Final | excluded | GeoTIFF re-export of the gdb GA potential rasters; gdb is canonical (also GA potential -> never a feature) |
| IOCG_Prospectivity.zip | IOCG_Final_D_norm | excluded | GeoTIFF re-export of the gdb GA potential rasters; gdb is canonical (also GA potential -> never a feature) |
| IOCG_Prospectivity.zip | IOCG_Final_P_norm | excluded | GeoTIFF re-export of the gdb GA potential rasters; gdb is canonical (also GA potential -> never a feature) |
| IOCG_Prospectivity.zip | IOCG_Final_S_norm | excluded | GeoTIFF re-export of the gdb GA potential rasters; gdb is canonical (also GA potential -> never a feature) |
| IOCG_Prospectivity.zip | IOCG_Final_T_norm | excluded | GeoTIFF re-export of the gdb GA potential rasters; gdb is canonical (also GA potential -> never a feature) |
| IOCG_Prospectivity.zip | TISA_Investigation_Area | excluded | data-acquisition focus-area boundary (Minerals FutureX), not geology; smaller than raster extent; context only |

GA criteria not mappable / not in package: S1a, T4, T5, T6, T7 (marked ^ or * in GA table).

## Rule 6 scan (deposit mentions in GA criterion text)

Location-derivation phrasing flagged: 0 criteria (none). Deposit mentions are association statements:

- S1b: "256 Most IOCG deposit show evidence of non-magmatic basinal or metamorphic fluid"
- S2: "192 Some IOCG deposits show evidence of contributions of deep-sourced, plausibly m"
- S4: "336 Empirical relationship observed between IOCG deposits and Fe-oxide rich pre-IOCG regional host rock packages Stew"
- S5: "d may represent sources of these metals in some or all IOCG deposits Stewart (2019)"
- S6: "ce of ore metals and sulfur, but uncertainty in linkages to deposits reflected in low Applicability Duan et al"
- P1: "28 Locations of IOCG deposits are fault- and shear-controlled Stewart (2019)"
- P2a: "32 Several major IOCG deposits are located in the hanging walls of major crustal domain bo"
- P4: "105 Several  major IOCG deposits are located at tops of 'fingers' of high conductivity in cr"

## Data checks (full resolution)

- **S4_vs_T1a**: identical=True, equal_fraction=1.000000, max_abs_diff=0.0, origins=(132.794677734, -14.185485839879062) vs (132.794677734, -14.185485839879062)
- **IOCG_C_S_norm_vs_S6/1000**: identical=True, equal_fraction=1.000000, max_abs_diff=8.583068811240935e-09, origins=(132.795, -14.185485839879062) vs (132.794677734, -14.185485839879062)
- **IOCG_C_D_norm_vs_D3/1000**: identical=True, equal_fraction=1.000000, max_abs_diff=5.578994755062183e-08, origins=(132.795, -14.185485839879062) vs (132.794677734, -14.185485839879062)

Zero-value evidence (`zero_is_missing` declared only for D3, P3):

- D3: zero_fraction=0.3820%, connected zero regions=1, min non-zero=4, n_unique=226
- P3: zero_fraction=0.3820%, connected zero regions=1, min non-zero=40, n_unique=232
- S6: zero_fraction=31.7562%, connected zero regions=3, min non-zero=333, n_unique=4
- P4: zero_fraction=30.6551%, connected zero regions=6, min non-zero=333, n_unique=4
