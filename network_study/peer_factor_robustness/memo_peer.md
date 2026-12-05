# Memo — peer-factor robustness (COMPLETE)

Date: 2026-12-05. Protocol frozen in `protocol_peer.md` before scoring.
Local parquet cache only; no downloads/pushes. Retrospective
sensitivity — not causal, not prospective.

## Setup verified

- 4 models/name: XP, XP+U, XP+F(PC1), XP+F+U (+EW variants), ridge
  a=10, train-only scaler, identical matched rows per name.
- F = PC1 of train-standardized trailing-15m peer RV (rv15 =
  sqrt of last-3-bin x_rv^2 sum on full grid, causal). Peer set =
  all other panel names; target excluded before standardization/PCA;
  stats/loadings frozen on common train rows G; asserted no peer
  substitution at test (same peers/w/mu/sd train+test).
- G sizes: june15 8,922; oct17 24,186; oct9 15,357 (MRNA listing
  ~Aug19 caps G AND restricts matched train rows to ~15.4k for the
  other 8 names — F requires ALL peers finite; disclosed).
- Diagnostics: PC1 eigen-share ~62–73%; loading stability (split-half
  cosine) ~0.98–0.999. Descriptive only; no MP/iid claims.

## Reproduction checks (passed)

- **June corrected benchmark: A_native = +0.320744%** — exact match
  to the required value (old bench_early incl. Apr29–30 warmup gave
  +0.326%; restricting train rows to May1+ reproduces +0.320744%).
- oct9 A_native = −1.4696% ≈ archival holdout −1.470% (same rows).
- oct17 A = −1.049% consistent with workshop ~−1.09%.

## Results — equal-name rel MSE %, 3-day block CI (neg = treatment better)

### june15 (15 names, 29 common test days)

| contrast | point | 95% CI | read |
|---|---|---|---|
| A: U vs base | +0.321 | [−0.59, +1.47] | null (replicates earlier) |
| B: U vs base+F | +0.157 | [−0.70, +1.13] | null |
| C: F vs base | **−1.411** | [−2.10, −0.65] | F helps |
| D: B−A (pp) | −0.164 | [−0.40, +0.01] | ~0 |

### oct17 (17 names, 37 days)

| contrast | point | 95% CI |
|---|---|---|
| A: U vs base | −1.049 | [−1.21, −0.82] |
| B: U vs base+F | −0.912 | [−1.03, −0.73] |
| C: F vs base | **−1.589** | [−3.22, −0.31] |
| D: B−A | **+0.137** | [+0.03, +0.24] |

### oct9 (9 names, 37 days)

| contrast | point | 95% CI |
|---|---|---|
| A: U vs base (matched) | −1.438 | [−1.59, −1.18] |
| A: U vs base (native) | −1.470 | [−1.64, −1.24] |
| B: U vs base+F | −1.018 | [−1.12, −0.85] |
| C: F vs base (PC1) | −1.616 | [−2.54, −0.68] |
| C: F vs base (EW) | **−2.076** | [−2.94, −1.23] |
| D: B−A | **+0.420** | [+0.27, +0.53] |

EW ≈ PC1 everywhere (max |diff| ~0.5pp on C_oct9; identical signs).

## Interpretation

1. **Peer vol is a real predictor**: F alone cuts MSE 1.4–2.1% on
   Oct panels and 1.4% even in June — a common equity-perp vol
   factor, not an artifact of the U recipe.
2. **U's gain partially overlaps peer vol**: controlling for F shrinks
   U's equal-name gain by +0.14pp (oct17, ~13% of gain) and +0.42pp
   (oct9, ~29%) — both CIs exclude zero → the overlap is real but U
   remains independently helpful (B still −0.9/−1.0%, CIs exclude 0).
3. **June stays null for U**: A and B CIs include zero; SKHX's +19%
   U-degradation persists with F (+14.6%) — name-specific, NOT
   explained by peer vol (its own C=+0.55%).
4. oct17/oct9 share identical test dates → not independent evidence;
   consistent direction across cohorts/panels is the claim, nothing
   broader.

## Limitations

- Retrospective; α=10/features frozen from later-period selection.
- June fit uses May only (not prospective); warmup Apr29–30 lags only.
- oct9 matched train ~15.4k rows vs native 24.2k (MRNA peer coverage)
  → A_matched −1.438 vs A_native −1.470 (+0.032pp disclosed).
- rv15 on unusable-day bins uses ffill'd ~0 x_rv (small, documented).
- Bootstrap circular blocks; ridge-only; MSE-only.
- Per-name extremes: oct9 KIOXIA C=−12.2% (peer factor very strong
  for Korea semi); oct17 SKHX C=−4.2%.

## Artifacts

`peer_fit_{panel}.pkl` (frozen fits), `common_dates_{panel}.csv`,
`coverage_peer_{panel}.csv`, `eigen_peer_{panel}.csv`,
`usable_days_orig.csv`, `coverage_orig.csv`, `book_minutes_orig.parquet`,
`out/preds_peer_{panel}.parquet` (~3.2M rows total),
`out/{metrics,per_name,loo,nat_vs_matched}_peer_{panel}.csv`,
`scripts: peer_lib.py freeze_peer.py score_peer.py metrics_peer.py
book_minutes_orig.py coverage_orig.py test_peer.py run_all.sh`.
