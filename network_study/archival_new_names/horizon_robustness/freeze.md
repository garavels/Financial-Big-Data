# Freeze — horizon robustness addendum (written BEFORE scoring)

Date: 2026-12-05. Addendum to `../protocol.md`; the published 15-minute
result remains primary and `../out/` is not overwritten. All outputs go
to `horizon_robustness/`.

## Fixed design (no retuning, no horizon picking)

- **Names:** the 9 eligible names frozen in `../cohort_eligible.csv`
  (SMSN, MSTR, MRVL, MRNA, CBRS, KIOXIA, COIN, LITE, RKLB).
- **Test dates:** 2026-10-12 .. 2026-11-17 UTC (same 37-day window).
- **Feature sets:** XP vs XPU, identical columns to the 15m bench
  (X + HAR lags + TOD harmonics vs + U). Ridge α=10, StandardScaler
  fit on train rows only, per-name fit — unchanged.
- **Usable-day mask:** identical `usable_days.csv` rule; applied before
  HAR so trailing controls respect gaps (same as 15m bench).
- **Targets:** `fwd_rv_H` for H ∈ {5, 15, 30, 60} minutes, computed
  with the EXACT `features.targets()` convention: sqrt of summed
  squared 1-min mid log-returns whose timestamps lie in
  `(bin_end, bin_end+H]` on the ffill'd per-minute mid series.
  H=15 regenerated fresh and used as a parity check against the
  stored `fwd_rv_15m` column and the saved predictions.
- **Coverage rule:** a bin is valid for horizon H iff every minute in
  `[bin_end, bin_end+H]` (H+1 timestamps) has book coverage in
  `book_minutes.parquet` — the forward window may not jump gaps or
  the archive end. Same rule as the 15m bench (H=15 → 16 minutes).
- **Purge:** per horizon, last allowed train bin satisfies
  `bin_end + H <= 2026-10-12 00:00 UTC` (train label must not extend
  past the first test origin). H=15 reproduces the original boundary
  (last train bin 2026-10-11 23:40).

## Analyses (both reported; neither overrides the primary 15m result)

1. **Native:** each horizon scored on its own maximal valid train/test
   rows (horizon-appropriate purge + coverage).
2. **Matched origins:** common masks across all four horizons —
   train rows must satisfy the strictest (60m) purge and be valid for
   EVERY horizon's target; test origins likewise. If the intersection
   is impractically small it is disclosed, not silently relaxed.

## Metrics (per horizon, native and matched)

- Per-name relative MSE `100*(MSE_XPU - MSE_XP)/MSE_XP` on identical
  rows; equal-name mean = primary statistic (negative = U helps).
- 95% CI: paired moving-block bootstrap over **common contiguous UTC
  calendar days** (every day 2026-10-12..2026-11-17). Block lengths
  1/3/5 days; **3-day primary**, 1/5 sensitivity. **The same bootstrap
  draws (seed 7) are used for every horizon** so intervals are
  comparable pointwise; cross-horizon differences are secondary only.
- Leave-one-name-out equal-name estimates per horizon.
- Per-name counts (train/test bins) reported per horizon.

## Verification gates (run before interpreting)

- Unit check: synthetic mid series → `targets_H` endpoints
  (inclusive/exclusive) verified by hand-computed values.
- Parity: regenerated `fwd_rv_15m` must equal stored column
  (max |diff| ~ 0) and native-H15 XP/XPU predictions must reproduce
  `../out/preds_holdout.parquet` on identical rows; any mismatch is
  explained before conclusions.
- Feature availability: all features are backward-looking within
  `[bin, bin+5m)`; forecast origin = bin end; HAR/seasonality causal.
  Verified by construction (same code path as frozen bench).

## Decision rule

Report point estimates and CIs for all horizons. No claim of a "best"
horizon; no retuning; positive language only where a CI excludes zero
in the improving direction, and only as a robustness statement about
the 15m primary result — not a new primary claim.
