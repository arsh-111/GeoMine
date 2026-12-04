# Feature table summary

191,718 valid cells x 31 feature columns (+ `footprint_frac`). Binary layers = fraction of the 2 km cell covered; ordinal/continuous = cell mean; all scaled 0..1. Resampling: GDAL `average` from ~90 m EPSG:4283 to the 2 km EPSG:3577 grid.

Partial edge cells (footprint_frac < 0.999): 910; min footprint_frac = 0.421.

ML feature columns (30): duplicates dropped = ['T1a'].

| column | component | kind | mean | frac_cells_>0 | n_missing | in_ml |
|---|---|---|---|---|---|---|
| S1b | source | binary | 0.0061 | 0.0116 | 0 | True |
| S2 | source | binary | 0.0673 | 0.0748 | 0 | True |
| S3a | source | binary | 0.0716 | 0.081 | 0 | True |
| S3b | source | binary | 0.0662 | 0.0717 | 0 | True |
| S4 | source | binary | 0.0043 | 0.0071 | 0 | True |
| S5 | source | binary | 0.0169 | 0.0176 | 0 | True |
| S6 | source | ordinal | 0.4507 | 0.6896 | 0 | True |
| D1a | energy | binary | 0.038 | 0.0413 | 0 | True |
| D1b | energy | binary | 0.0498 | 0.0558 | 0 | True |
| D1c | energy | binary | 0.0916 | 0.0981 | 0 | True |
| D2a | energy | binary | 0.1071 | 0.1151 | 0 | True |
| D2b | energy | binary | 0.0855 | 0.0896 | 0 | True |
| D2c | energy | binary | 0.114 | 0.129 | 0 | True |
| D2d | energy | binary | 0.0541 | 0.0612 | 0 | True |
| D3 | energy | continuous | 0.421 | 0.9964 | 696 | True |
| P1 | pathway | binary | 0.2069 | 0.2721 | 0 | True |
| P2a | pathway | binary | 0.1904 | 0.1971 | 0 | True |
| P2b | pathway | binary | 0.0267 | 0.0332 | 0 | True |
| P3 | pathway | continuous | 0.3061 | 0.9963 | 704 | True |
| P4 | pathway | ordinal | 0.4735 | 0.7058 | 0 | True |
| T1a | deposition | binary | 0.0043 | 0.0071 | 0 | False |
| T1b1 | deposition | binary | 0.0215 | 0.0274 | 0 | True |
| T1b2 | deposition | binary | 0.0057 | 0.0137 | 0 | True |
| T1b3 | deposition | binary | 0.0081 | 0.0186 | 0 | True |
| T1b4 | deposition | binary | 0.0169 | 0.0343 | 0 | True |
| T1c1 | deposition | binary | 0.0019 | 0.0034 | 0 | True |
| T1c2 | deposition | binary | 0.0036 | 0.0074 | 0 | True |
| T1c3 | deposition | binary | 0.0089 | 0.0177 | 0 | True |
| T1c4 | deposition | binary | 0.019 | 0.0362 | 0 | True |
| T2 | deposition | binary | 0.0133 | 0.0221 | 0 | True |
| T3 | deposition | binary | 0.0143 | 0.0209 | 0 | True |
