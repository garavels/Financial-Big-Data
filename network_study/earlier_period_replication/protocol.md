# Protocol — earlier-period replication (FROZEN before scoring)

Date: 2026-12-05. Isolated under `network_study/earlier_period_replication/`;
all prior results untouched. Hydromancer HF reservoir only; no paid
data, no collector, no pushes.

## Question

Does the XP-vs-XPU wallet-activity result replicate on an **earlier**
calendar period? The feature recipe and hyperparameters were selected
using Jul–Nov 2026 data — this is a retrospective robustness check,
NOT a prospective test. Models are fit on May data only.

## Fixed design

- **Names:** original 17 xyz equity perps only (config.COINS):
  NVDA TSLA GOOGL INTC AMD MU AAPL MSFT AMZN META HOOD SNDK SKHX
  CRCL SPCX NBIS CRWV. No replacements, no date shifts.
- **Dates (UTC):** warmup 2026-04-29..30; train 2026-05-01..05-31;
  test 2026-06-01..06-30. Books/candles also extracted for 2026-07-01
  so June-30 late-day target windows are not artificially truncated
  (fills not needed past Jun 30).
- **Target:** `fwd_rv_15m` — sqrt of summed squared 1-min book-mid log
  returns over `(bin_end, bin_end+15m]`; 5-min origins. Identical
  `features.targets()` construction.
- **Features:** identical `features.py` X/U construction (no topology),
  XP = X + HAR lags (15m/1h/24h trailing RV) + TOD harmonics;
  XPU = XP + U. Ridge α=10, StandardScaler fit on train rows only,
  per-name fit. No other models this pass.
- **Purge:** train bin kept iff `bin_end + 15m <= 2026-06-01 00:00 UTC`
  (last train bin 2026-05-31 23:40). Test origins `bin >= 2026-06-01`.
- **Coverage masks (frozen rules):**
  - `usable_day(name,date)` = fills>0 AND books>0 AND candles>0 rows
    for that coin-day (no invented zeros: days failing this are
    dropped entirely before HAR).
  - book-minute coverage: a bin is scored iff all 16 minutes
    `[bin_end, bin_end+15m]` have ≥1 book snapshot (same rule as the
    archival holdout; archive end / gaps excluded).
  - Eligibility (coverage-only, computed BEFORE scoring):
    * May: ≥20 days with ≥100 fills AND usable book data
    * June: ≥27 of 30 days usable, where June-usable additionally
      requires book-minute coverage ≥90% of the day's minutes
      (fixed explicit rule).
  - Common valid test dates = intersection of usable test dates across
    eligible names, frozen in `common_dates.csv` before scoring.
- **Metrics:** per-name relative MSE `100*(MSE_XPU-MSE_XP)/MSE_XP` on
  identical rows; equal-name mean primary; paired moving-block
  bootstrap over **common contiguous UTC days** in June (block 3d
  primary, 1d/5d sensitivity, seed 7, 500 draws); leave-one-name-out.
  Point estimate and interval use the same estimand (equal-name mean
  of per-name ratios over resampled day blocks). Effective days =
  number of common UTC days actually contributing.
- **Decision rule:** report whatever comes out, including null or
  negative. Positive language only if the improving-direction CI
  excludes zero; no claim of prospective validity.

## Resource bound

Wall-clock cap **4 hours** for the whole attempt (extraction +
benchmark). Extraction is resumable per-day; if the cap hits, partial
day-files are preserved and the exact blocker is reported — the sample
is never silently trimmed.
