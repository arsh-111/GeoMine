# Findings
- Data: 31 usable input rasters of 32 (dropped: Blank_raster); 28 strict IOCG deposits used as labels (16 inside TISA; mask 'footprint') -> 28 unique deposit pixels; 60,000 background (unlabelled) pixels.
- Validation: 5 spatial folds of 50 km blocks with a 10 km buffer; deposits sit in only 13 blocks, so every metric has wide uncertainty (see the CIs).
- Best trained model: Random forest: capture@10% 0.89 [0.79-1.00], ROC-AUC 0.942 [0.862-0.985], PR-AUC 0.031 (random 0.0005).
- Label-free mineral-systems baseline: capture@10% 0.71 [0.54-0.89], ROC-AUC 0.903.
- GA maps (baseline only, optimistic): IOCG_Final capture@10% 0.57, ROC-AUC 0.874; IOCG_C capture@10% 0.36, ROC-AUC 0.801
- The capture@10% CIs of the best model and the label-free baseline overlap, so these data cannot separate them; prefer the simpler, explainable score unless the gap grows with more deposits.
- 'Random forest' was picked as best after seeing these same out-of-fold scores, so its numbers are slightly optimistic (a nested selection would remove that).
- Threshold metrics (Random forest): F1 0.04 +- 0.03, recall 0.49, flagged area 1.2% (precision is relative to the background sample).
- Brier / log-loss (Random forest): 0.004 / 0.021; outputs are class-balanced scores, not calibrated probabilities.
- TISA-only sensitivity (16 deposits): Random forest capture@10% 0.94, GA IOCG_Final 0.94 - GA's map ranks the Tennant Creek field far better than the Mount Isa district.
- Identical layers (Spearman >= 0.99): S4_norm_int = T1a_norm_int - the same evidence is counted in two components (and twice in the label-free baseline).
- Lowest-ranked held-out deposits for Random forest: Rover 1 (p0.50), Kalman (p0.85), Roseby (including Be (p0.87)

# Recommended next steps
- Report the ranking with its CI; with deposits in few blocks, add more folds' worth of data (sensitivity labels, other districts) before claiming one model beats another.
- Try PU-specific corrections (e.g. Elkan-Noto, or bagging as in Part C) and tune hyperparameters with nested spatial CV.
- Calibrate only if a probability-like output is ever needed, and then against a PU-aware prior - never present scores as probabilities of mineralisation.
- Investigate the low-scoring held-out deposits (oof_percentiles.csv.gz) for coverage gaps in their layers.