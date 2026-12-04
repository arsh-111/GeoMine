# Stretch: per-cell uncertainty and component ablations

## Per-cell uncertainty (Model A)

55 refits: 5 spatial-fold training sets + 50 bootstrap resamples of the 12 positive 50 km blocks (C = 0.003). Spread is in regional-percentile points. Distance bands use known deposits for this diagnostic only (never as a feature).

| band | cells | mean_pct_std | mean_p10_p90 |
|---|---|---|---|
| <25 km | 5481 | 12.12 | 28.71 |
| 25-100 km | 23267 | 12.62 | 30.96 |
| 100-250 km | 53637 | 10.3 | 25.41 |
| >250 km | 109333 | 7.92 | 19.61 |

Cells with mean percentile >= 90: 14,793; share of them in the top 10 % in >= 80 % of refits: 0.81. Output: data/outputs/uncertainty.parquet (pct_std, pct_p10_p90_width, top10_share).

## Component ablations (reported only - not used to pick a design)

| variant | auc | n_pos | capture@5 | capture@10 | capture@20 |
|---|---|---|---|---|---|
| model_A (full) | 0.826 | 25 | 0.72 | 0.8 | 0.8 |
| model_A - source | 0.867 | 25 | 0.6 | 0.64 | 0.84 |
| model_A - energy | 0.84 | 25 | 0.68 | 0.76 | 0.8 |
| model_A - pathway | 0.776 | 25 | 0.64 | 0.76 | 0.76 |
| model_A - deposition | 0.825 | 25 | 0.72 | 0.8 | 0.8 |
| baseline (full) | 0.904 | 25 | 0.6 | 0.72 | 0.76 |
| baseline - source | 0.84 | 25 | 0.464 | 0.68 | 0.76 |
| baseline - energy | 0.911 | 25 | 0.64 | 0.72 | 0.88 |
| baseline - pathway | 0.902 | 25 | 0.6 | 0.72 | 0.8 |
| baseline - deposition | 0.876 | 25 | 0.305 | 0.56 | 0.8 |
| baseline eps=0.001 | 0.903 | 25 | 0.6 | 0.72 | 0.76 |
| baseline eps=0.01 | 0.904 | 25 | 0.6 | 0.72 | 0.76 |
| baseline eps=0.05 | 0.907 | 25 | 0.6 | 0.76 | 0.76 |

Paired differences vs the full variant (same block-bootstrap resamples):

| comparison | metric | estimate | lo | hi | p_diff_le_0 |
|---|---|---|---|---|---|
| model_A - source - model_A (full) | auc | 0.041 | -0.054 | 0.207 | 0.291 |
| model_A - source - model_A (full) | capture@10 | -0.16 | -0.31 | 0.0 | 1.0 |
| model_A - energy - model_A (full) | auc | 0.014 | -0.008 | 0.045 | 0.106 |
| model_A - energy - model_A (full) | capture@10 | -0.04 | -0.158 | 0.0 | 1.0 |
| model_A - pathway - model_A (full) | auc | -0.051 | -0.153 | 0.039 | 0.686 |
| model_A - pathway - model_A (full) | capture@10 | -0.04 | -0.188 | 0.148 | 0.718 |
| model_A - deposition - model_A (full) | auc | -0.001 | -0.01 | 0.009 | 0.562 |
| model_A - deposition - model_A (full) | capture@10 | 0.0 | 0.0 | 0.0 | 1.0 |
| baseline - source - baseline (full) | auc | -0.065 | -0.134 | -0.027 | 1.0 |
| baseline - source - baseline (full) | capture@10 | -0.04 | -0.143 | 0.0 | 1.0 |
| baseline - energy - baseline (full) | auc | 0.006 | -0.038 | 0.054 | 0.366 |
| baseline - energy - baseline (full) | capture@10 | 0.0 | 0.0 | 0.0 | 1.0 |
| baseline - pathway - baseline (full) | auc | -0.003 | -0.016 | 0.011 | 0.686 |
| baseline - pathway - baseline (full) | capture@10 | 0.0 | 0.0 | 0.0 | 1.0 |
| baseline - deposition - baseline (full) | auc | -0.028 | -0.072 | 0.016 | 0.886 |
| baseline - deposition - baseline (full) | capture@10 | -0.16 | -0.478 | 0.057 | 0.934 |
| baseline eps=0.001 - baseline (full) | auc | -0.001 | -0.004 | -0.0 | 1.0 |
| baseline eps=0.001 - baseline (full) | capture@10 | 0.0 | 0.0 | 0.0 | 1.0 |
| baseline eps=0.01 - baseline (full) | auc | 0.0 | 0.0 | 0.0 | 1.0 |
| baseline eps=0.01 - baseline (full) | capture@10 | 0.0 | 0.0 | 0.0 | 1.0 |
| baseline eps=0.05 - baseline (full) | auc | 0.003 | 0.001 | 0.006 | 0.0 |
| baseline eps=0.05 - baseline (full) | capture@10 | 0.04 | 0.0 | 0.136 | 0.358 |
