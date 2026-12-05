# Protocol — archival cross-name holdout (FROZEN before scoring)

Date frozen: 2026-12-03. Status: locked prior to any test-window scoring.

## Question

Does the frozen **wallet-activity recipe** (XP → XPU, i.e. adding U
features to market+HAR) generalize to xyz equity perps that were never
in the development set? This is a **cross-name** holdout, NOT a fresh-
market-period replication.

## Cohort (fixed, retrospective selection — disclosed)

Candidate names were proposed from full Oct/Nov volume metadata, so
selection is **retrospective**. The 9 names are fixed a priori:
SMSN, MSTR, MRVL, MRNA, CBRS, KIOXIA, COIN, LITE, RKLB (xyz: venue).
No name may be swapped after eligibility is computed.

## Data

- Source: Hydromancer `hyperliquid-reservoir` HF snapshot only (CC-BY-4.0),
  files through 2026-11-17. No other provider, no WS collector data.
- Extracted: fills (both wallet sides per fill row), top-of-book+top-5
  book snapshots, 1m candles — column-projected, coin-filtered at read.
- Span: 2026-07-18 → 2026-11-17 (2 warmup + analysis days, same as orig).
- Features computed per name from its own fills/books only.

## Frozen pipeline (identical to workshop_benchmark)

- Target: `fwd_rv_15m` — 15-min forward realized volatility of 1-min
  log-mid returns (book mid series), vol scale.
- XP = X_COLS + HAR lags (15m/1h/24h trailing RV) + TOD harmonics.
- XPU = XP + U_COLS (wallet activity). **No Z, no topology, no cash.**
- Transform: log1p on LOG1P cols, NaN→0 (same as analysis_common).
- Model: Ridge α=10.0, StandardScaler fit on train rows only.
- Purge: drop train bins whose 15-min label window intersects the test
  start (equivalent to workshop's last-3-bins purge at the boundary).
- Per-name chronological split on common dates:
  - TRAIN: bins with date < 2026-10-12 (within 2026-07-20..2026-11-17)
  - TEST:  bins with 2026-10-12 ≤ date ≤ 2026-11-17 (~37 days)
- Instrument-specific fitting/scaling uses ONLY the name's own pre-test
  rows. Original-17 labels are never used in any fit.

## Eligibility rule (computed BEFORE scoring, from coverage only)

A name is eligible iff, using only pre-test-start information plus raw
coverage counts (no labels, no losses):
- fills present on ≥90% of test-window days, AND
- ≥10 distinct train-window dates with ≥100 fills each.
Names failing are excluded and listed; no substitution.

## Metrics (identical rows per XP/XPU pair)

- Per-name: relative MSE change = (MSE_XPU − MSE_XP)/MSE_XP on the
  name's test rows (negative = wallet activity helps).
- Pooled primary: **equal-name** mean of per-name relative MSE.
- Uncertainty: paired block bootstrap over COMMON UTC days shared by all
  names; primary block = 3 days, sensitivity 1 and 5 days; 500 reps,
  seed 7. A name contributes a day only if it has ≥1 test row that day
  (missing days handled by equal-name weighting per day-count).
- Leave-one-name-out pooled estimates.
- Positive claim ONLY if the improving-direction interval excludes zero.

## Trades-only sensitivity

Only if book coverage proves incomplete for a name (then that name moves
to a separately named `trades_only` variant, never mixed into primary).
Books are expected complete — verified during eligibility.

## Not claimed

No inference over untested assets, no temporal-stability claim, no
trading signal. Retrospective cohort caveat stands.
