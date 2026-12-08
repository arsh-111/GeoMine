# Explanations & reliability summary

191,718 cells. Exact identities (max |error|): deductions 2.8e-14, layer points 4.3e-14 (score = 1 floor + layer points = 100 - deductions); Model A 1.1e-14, Model B 1.4e-14 (contributions + intercept = log-odds); PU bagging 2.1e-14 (integrated gradients + reference value = mean member log-odds).

## Confidence levels

| high | medium | low |
|---|---|---|
| 30105 | 92630 | 68983 |

## Flag counts (cells)

| missing | thin | edge | far | unstable | disagree | offshore |
|---|---|---|---|---|---|---|
| 1400 | 102234 | 717 | 162970 | 30635 | 74436 | 40589 |

Offshore = approximate hand-drawn Gulf polygon (configs/places.yaml), not data-derived.

## Candidate cells for acceptance Q8 (score >= p90, confidence low, thin or missing, onshore)

| cell_id | lon | lat | score | percentile | missing_layers | thin_layers | confidence |
|---|---|---|---|---|---|---|---|
| c_265_430 | 140.944 | -18.703 | 100.0 | 100.0 | D3 |  | low |
| c_264_426 | 140.867 | -18.69 | 100.0 | 100.0 | D3 |  | low |
| c_266_431 | 140.964 | -18.72 | 100.0 | 100.0 | D3 |  | low |
| c_266_430 | 140.945 | -18.721 | 100.0 | 100.0 | D3 |  | low |
| c_265_426 | 140.868 | -18.708 | 100.0 | 100.0 | D3 |  | low |
| c_263_429 | 140.922 | -18.668 | 99.968 | 99.168 | D3 |  | low |
| c_264_425 | 140.848 | -18.691 | 98.614 | 99.025 | D3 |  | low |
| c_266_426 | 140.87 | -18.726 | 97.029 | 98.892 | D3 |  | low |
| c_264_429 | 140.924 | -18.686 | 96.425 | 98.85 | D3 |  | low |
| c_265_428 | 140.906 | -18.705 | 96.239 | 98.836 | D3 |  | low |
