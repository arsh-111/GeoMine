# Phase 1 — Environment & Data Audit: status (2026-12-04)

All numbers below come from executed scripts; source files are listed for each.

## Environment
| Check | Result | Evidence |
|---|---|---|
| pixi env (conda-forge, win-64) | installed, but **cannot run natively**: Windows Smart App Control (enforce mode) blocks unsigned conda-forge DLLs (`python.exe` exit `0xC0E90002`, Code Integrity events 3033/3077/3118) | Windows CodeIntegrity log |
| Docker `pipeline` image (same `pixi.lock`, linux-64) | built; all Phase 1 steps executed inside it | `Dockerfile` |
| GDAL ≥ 3.7 | **passed**, GDAL 3.12.3 (rasterio 1.4.4, pyogrio 0.12.1) | `smoke_test_gdal.json` |
| OpenFileGDB raster capability | **passed** | `smoke_test_gdal.json` |
| Open a raster inside the geodatabase | **passed**, `IOCG_Input_Data.gdb:D3_norm_int`, 10464×9006, Int32 | `smoke_test_gdal.json` |

## Downloads (all HTTP 200, size = Content-Length, readable; SHA-256 now pinned in `configs/data_sources.yaml`)
See `download_manifest.md`. Dataset 1 ZIP is 102,321,657 bytes (1,005 members). Appendix A has 1,052,874 bytes, sheets `Australia` and `References`. The reference PDF and Appendices B, C and D all downloaded and opened.

## Package inventory (`gdb_inventory.{md,csv,json}`)
- 2 geodatabases: `IOCG_Input_Data.gdb` holds 32 rasters and `IOCG_Prospectivity.gdb` holds 10 rasters. 0 rasters failed.
- Nested ZIPs `IOCG_Input_Data.zip` and `IOCG_Prospectivity.zip` contain GeoTIFF copies of the same 42 rasters, plus the shapefile `TISA_Investigation_Area`.
- **1 layer is unreadable:** `IOCG_Prospectivity.gdb/TISA_Investigation_Area` uses Esri Compressed Data Format, which GDAL's OpenFileGDB driver doesn't support. A readable copy of the layer exists in the nested ZIP (shapefile, 1 polygon, EPSG:4283).
- The inventory found **no deposit or occurrence vector layers** in the package.
- Input rasters: names `S*`, `T*`, `P*`, `D*` with suffix `_norm_int` (values 0–1000). Most are binary (about 2 unique values). `S6`, `P4` and `D3` are multi-valued, and `P3` has about 232 values. `Blank_raster` is all 1s.
- GA potential maps: `IOCG_Final*` and `IOCG_C*`, each with `_S/_D/_P/_T_norm` components. These are **baseline-only under Rule 1**. **Corrected 2026-12-04:** the earlier guess here (D = deposition, T = thermal) was wrong. GA's assessment-criteria table gives S = sources -> source, **D = energy drivers -> energy**, P = pathways -> pathway, **T = depositional gradients (traps) -> deposition**. `IOCG_Final` = Comprehensive model; `IOCG_C` = Coverage (consistently-mapped) model (see `layer_audit.md`).
- **Verified 2026-12-04 (pixel-wise, `layer_audit.md`):** the means of `IOCG_C_S_norm` and `S6_norm_int`/1000 are equal (0.449345), and so are those of `IOCG_C_D_norm` and `D3_norm_int`/1000 (0.420341). The full-resolution comparison shows these layers are identical pixel for pixel.

### Quirks to handle in Phase 2
1. The geodatabase input rasters have **no NoData value set** (valid fraction ≈ 1.0 everywhere). Their GeoTIFF copies declare NoData = 2147483647. The difference has not been examined yet.
2. `P3_norm_int` in the geodatabase reports CRS **EPSG:4326**; every other raster reports EPSG:4283.
3. The GeoTIFF copies are 10465×9007 pixels, one pixel larger than the geodatabase rasters (10464×9006).
4. Raster extent is lon 132.795–141.515, lat −21.690 to −14.185, at 0.000833° (~90 m) resolution. This is **smaller than the brief's study-area bbox** (130.25–142.12 E, 13.11–22.55 S).
5. The `TISA_Investigation_Area` polygon (lon 133.5–141.0, lat −21.0 to −15.0) is labelled "Minerals FutureX focus area". Its description is about where data were acquired, and it is smaller than the raster extent.

## Appendix A (`appendix_a_inspection.md`): descriptive only, no class decisions made
- 1,094 deposits nationally; 25 have no coordinates. 178 fall in the brief's study-area bbox.
- Classification columns: `Principal deposit environment/group/type`, plus `Deposit environment/group/type 1..3`. Coordinates are `Longitude`/`Latitude`; IDs are `ENO` (1,044 non-null) and `MINLOCNO`. All of these match the Appendix C hierarchy (`Deposit_Environment` > `Deposit_Group` > `Deposit_Type`, with DE/DG/DT codes).
- Appendix C places `Iron oxide copper-gold` (DG 801) under `Regional metasomatic` (DE 8), with types `Olympic Dam-type copper-gold-uranium` (80101), `Ernest Henry-type copper-gold` (80102) and `Tennant Creek-type copper-gold` (80103). `Iron oxide apatite` (DG 802) is a separate group.
- Candidate strict filter (**not yet committed**): `Principal deposit group == "Iron oxide copper-gold"`. It gives 43 deposits nationally with coordinates and **29 in the brief's bbox**. Of those 29, **16** are inside the `TISA_Investigation_Area` polygon and **28** are inside the raster extent (Osborne, lat −22.09, is outside).
- Records that mention IOCG only in secondary type columns, found in a study-area search: Lady Ella, Nobles Nob and Northern Star (principal type supergene/oxide; `Deposit type 1` is IOCG), and Mount Colin (principal type `Skarn copper`). These are candidates for a "broad" sensitivity variant only.

## Open decisions at end of Phase 1 audit (all resolved 2026-12-04, see "Decisions taken")
1. **Grid extent and valid-cell mask:** brief bbox vs GA raster extent vs investigation polygon. The choice changes the positive count (29 / 28 / 16).
2. **Strict IOCG rule:** principal group only, or also count deposits whose primary IOCG type sits under a supergene overprint.
3. **Native Windows environment:** keep Docker-only execution, or turn Smart App Control off (it can't be turned back on without reinstalling Windows).

## Decisions taken (2026-12-04)

1. Grid extent = GA raster footprint. Grid: 434 x 479 cells of 2 km in EPSG:3577; 191,718 valid cells. This is fewer than CLAUDE.md's "~330,000", which assumed the brief's bbox.
2. Strict labels = principal group `Iron oxide copper-gold`: 28 deposits in 25 unique cells. Sensitivity set: +4 deposits / +4 cells (`label_counts.md`). Osborne is dropped at the footprint step.
3. Docker-only execution; Smart App Control stays enabled.
4. Sea cells: no reliable data-derived boundary was found (`sea_boundary_probe.md`), so sea cells are kept and documented as a limitation.
