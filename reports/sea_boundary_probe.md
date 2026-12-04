# Sea-cell boundary probe

Question: does any layer in the two primary files reliably separate Gulf of Carpentaria (sea) cells from land? Values at fixed sample points (0..1000 GA-normalised):

| layer | gulf_central | gulf_south | gulf_west | tennant_creek | mount_isa | cloncurry |
|---|---|---|---|---|---|---|
| S6 | 1000 | 1000 | 1000 | 0 | 333 | 1000 |
| P4 | 1000 | 1000 | 1000 | 0 | 0 | 1000 |
| D3 | 271 | 168 | 409 | 738 | 458 | 336 |
| P3 | 231 | 183 | 435 | 327 | 324 | 349 |
| P1 | 0 | 0 | 0 | 1000 | 1000 | 0 |
| S2 | 0 | 0 | 0 | 1000 | 0 | 0 |

Union of 16 solid-geology proxies > 0 covers 37.8% of the footprint; its empty areas include the Gulf AND large covered land areas.

![probe](figures/sea_boundary_probe.png)

## Conclusion

- AusLAMP S6/P4: smooth long-wavelength fields continue across the Gulf; sea samples are at the class *maximum* (likely conductive seawater/sediments), so they are not a land mask and will *raise* sea-cell values for these layers.
- AusREM D3/P3: coarse blocks continuous over the sea; zeros are one isolated block per layer, not the coast.
- Solid-geology union: absent over the sea but also over extensive covered land - not a coastline.

**No reliable data-derived sea boundary exists in the primary files. Sea cells are kept and documented as a known limitation** (configs/grid.yaml `sea_mask: null`). Phase 2+ must state that Gulf cells inherit AusLAMP-high values; targets in the Gulf must be read with that caveat.
