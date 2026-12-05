# Cross-market volatility pilot — frozen protocol

Frozen 2026-12-03 BEFORE any scoring. Isolated under
`network_study/cross_market_pilot/`; prior artifacts untouched.

## Data

- **Cash**: `syncster-data/historical-market-data` 1m parquets,
  `data/stocks/1m/{N/NVDA,T/TSLA,G/GOOGL}.parquet` (public, no token).
  SHA256 recorded in `out/source_audit.csv`. Columns ts(symbol OHLCV);
  **ts = bar open time** (verified: volume bursts at 13:30 open and
  20:00 close stamps on 2026-10-23).
- **Perp**: cached `features_{NVDA,TSLA,GOOGL}.parquet` (real, not
  placebo). Perp `bin` = 5-min interval START; features known at bin end.
- **Overlap**: 2026-07-20 → 2026-10-23, 69 US regular sessions common to
  all three names; TSLA has 1 session with 2 missing minute bars.
  Regular session = 13:30–20:00 UTC (EDT throughout window).

## Timing convention (audited)

- Origin T on 5-min grid, **14:30 ≤ T ≤ 19:45 UTC** (63 origins/day):
  full 60-min trailing cash window available; target window inside
  session. Rows require all needed bars present (missing-minute rule).
- Known at T: cash bars stamped ≤ T−1 (close ≤ T); perp bin
  [T−5min, T) (end ≤ T); perp `px_last` same bin; cash `close` of bar
  T−1.
- **Target**: next-15-min cash RV = Σ m_t² over bars t = T..T+14, where
  m_t = log(close_t / close_{t−1}) on consecutive regular-session bars.
  Requires bars T−1..T+14 present, same session. Variance units.
- **Basis** = log(perp px_last[T−5,T) / cash close[T−1]) — both known at
  T → SAFE, included in B.
- Conservative lag: cash features use bars ≤ T−1 only (bar T−1 closes at
  T). Sensitivity: none needed beyond this — convention verified, not
  assumed. (If ts were close-time, all cash inputs would shift +1min;
  volume-burst evidence rules this out.)

## Feature sets (identical rows)

- **A (cash-only)**: cash_rv_15m, cash_rv_1h, cash_rv_sod,
  cash_ret_15m, cash_ret_sod, cash_vol_15m (mean $ vol),
  minutes_since_open, sin/cos minute-of-day.
- **B**: A + perp market: x_ret, x_ret_lag1, x_rv, x_rv_lag1, x_vol,
  x_ntrades, x_ofi, x_spread, x_bookimb, basis.
- **C**: B + perp wallet activity U_COLS (11 cols). NO topology (Z
  excluded by design).

Transforms: log1p on count/volume cols (same LOG1P set + cash counts),
NaN→0; all scalers fit on train only.

## Splits & tuning (chronological, per-asset aligned days)

- Dates pooled across names but rows kept per-asset. 60% train / 20%
  validation / 20% holdout by trading-day order; **purge = 3 origins**
  (15-min label / 5-min grid) at each boundary.
- Tune on train→validation ONLY. Ridge: alpha ∈ {0.3,1,3,10,30,100}
  (6). HGB: 8 fixed configs (lr×leaves×l2 grid, max_iter=200,
  early_stopping=False, seed=7). Pick best-val per family.
- **Family selection on B validation** (best ridge vs best HGB);
  winner family then tunes C with identical grid (matched effort).
- Final: refit chosen (family, set, alpha/params) on train+val
  (purged), score frozen holdout ONCE. No retuning on test; nulls
  reported as-is.
- Baselines (descriptive): persistence = cash_rv_15m; HAR-linear =
  ridge(alpha=1) on [cash_rv_15m, cash_rv_1h, cash_rv_sod, sin, cos,
  minutes_since_open].

## Primary endpoint

Asset-equal relative MSE change **C vs B** within selected family:
rel_a = (MSE_C,a − MSE_B,a)/MSE_B,a per name; primary = mean_a rel_a.
Paired 95% interval: bootstrap resampling **common trading-day blocks**
(all names' rows for a sampled day together), 1000 reps, percentile.
Block-length sensitivity: 1-day vs 5-day contiguous blocks.
Report # test days. Multiplicity: no per-asset significance claims
without correction; no SOTA/generalization claims; if primary CI
includes 0 → report null, no improvement claim.

Secondary: B vs A, pooled MSE, other family, per-name estimates,
leave-one-name-out, QLIKE skipped (variance target already; MSE primary).

## Diagnostics (not assumptions)

- Join sizes per ticker/date; stock-vs-perp contemporaneous RV
  correlation per ticker (perp x_rv bin vs cash trailing RV same window).
