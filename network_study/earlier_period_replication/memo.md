# Memo — earlier-period replication (COMPLETE: NULL/ MIXED result)

Date: 2026-12-05. Protocol frozen in `protocol.md` BEFORE any scoring;
coverage freeze re-taken on final files BEFORE scoring. Local files
only; no downloads/collector/pushes. Prior audit preserved as
`*_v1.csv`.

## Data final state (verified)

- fills **63/63**, candles **64/64**, books **63/64** day-files
  (2026-04-29..06-30 fills; ..07-01 books/candles). Only missing:
  `books_2026-06-18.parquet` (HF timeouts exhausted retries).
- All parquet files pass `pq.read_metadata` (0 corrupt).

## Coverage freeze (final, pre-scoring)

- **ELIGIBLE 15/17:** NVDA TSLA GOOGL INTC AMD MU AAPL MSFT AMZN META
  HOOD SNDK SKHX CRCL CRWV — May 31/31 usable days ≥100 fills,
  June 29/30 june-usable (fills>0 & books>0 & candles>0 & book-minute
  coverage ≥90%).
- **INELIGIBLE:** SPCX (first fill 2026-05-17 → 15 May days <20),
  NBIS (first fill 2026-06-09 → 0 May days). Listing effects; no
  replacements per protocol.
- **Common test dates: 29** (all June days except 2026-06-18).
- Prior freeze (62-book-file state, 28 common dates) preserved in
  `*_v1.csv`.

## Verification (all passed)

- **Purge:** last train bin 2026-05-31 23:40 for every name — its
  15-min label window ends exactly at 2026-06-01 00:00 UTC.
- **Coverage:** 16-minute book-coverage rule; only 4 bins/name dropped
  (June-30 archive tail). n_train=9,498, n_test=8,348 per name —
  identical rows XP vs XPU (same masks, same bins).
- **Point/bootstrap same estimand:** equal-name mean of per-name
  relative MSE over resampled contiguous UTC-day blocks; bootstrap
  calendar = every day 2026-06-01..06-30 (June 18 stays inside blocks,
  contributes nothing — truly contiguous).
- **Effective days:** 29 common test days; 8,348 test bins/name
  (29×288 − 4 tail).

## Results — equal-name rel MSE %, XPU vs XP (neg = wallet activity helps)

| block | rel MSE % | 95% CI | effective days |
|---|---|---|---|
| 1-day | **+0.326** | [−0.689, +1.428] | 29 |
| **3-day (primary)** | **+0.326** | [−0.771, +1.442] | 29 |
| 5-day | **+0.326** | [−0.704, +1.616] | 29 |

**NULL result: pooled interval includes zero; no improving claim.**

Per-name rel MSE % (14/15 negative, SKHX extreme outlier):

| name | rel MSE % | name | rel MSE % |
|---|---|---|---|
| SNDK | −3.29 | CRWV | −0.23 |
| INTC | −3.01 | META | −0.01 |
| MU | −2.47 | TSLA | −0.25 |
| MSFT | −1.17 | AMZN | −0.28 |
| GOOGL | −0.91 | NVDA | −0.35 |
| AMD | −0.58 | AAPL | −0.41 |
| HOOD | −0.49 | CRCL | −0.43 |
| **SKHX** | **+18.76** | | |

Leave-one-out: dropping SKHX → equal-name **−0.99%**; every other
drop stays in [+0.35, +0.58]. The pooled sign is entirely determined
by SKHX.

## Interpretation (bounded, honest)

- The wallet-activity recipe **does not robustly replicate** on
  May–June 2026 at the pooled level: point estimate slightly positive,
  all CIs include zero.
- Without SKHX the direction matches later periods (~−1%), but SKHX's
  +18.8% degradation is a genuine per-name failure — the same name
  that behaved anomalously in the workshop placebo analysis. Whether
  this is a regime/name-specific artifact or noise cannot be
  determined from this sample; it is reported as observed.
- Consistent with protocol: recipe/α/features were selected on
  Jul–Nov data; this is a retrospective robustness check, not
  prospective validation.

## Limitations

- Retrospective cohort recipe; SPCX/NBIS excluded by listing dates
  (coverage rules, not outcomes).
- 29 effective days, single seed, ridge-only, α=10 frozen.
- One missing book day (2026-06-18) affects all names equally.
- SKHX outlier dominates equal-name mean; median per-name effect is
  negative (~−0.4%) — the pooled estimand is sensitive to it by
  construction (equal-name, not pooled-MSE).
- No QLIKE; MSE-only per frozen spec.

## Reproduce

```
cd network_study/earlier_period_replication
bash run_all.sh    # local steps only (extract steps are comments)
```

Artifacts: `out_early/preds_early.parquet`,
`out_early/{pooled,per_name,loo,coverage}_early*.csv`,
`coverage_early.csv`, `usable_days_early.csv`,
`cohort_eligible_early.csv`, `common_dates.csv`, `book_minutes_early.parquet`,
`probe_early.csv`, `protocol.md`, `freeze`-equivalent rules in
protocol, this memo. Prior audit preserved as `*_v1.csv`.
