# Memo — archival cross-name holdout (COMPLETE)

Date: 2026-12-05. Protocol frozen in `protocol.md` BEFORE any scoring;
all gap-safety rules below were fixed coverage-only, also before scoring.

## Question

Does the wallet-activity feature recipe (U added to market X) improve
15-min forward RV forecasts on **previously unmodeled** xyz equity perps?
Cross-name generalization test — NOT a fresh-period replication.
Cohort selection is retrospective (disclosed in protocol).

## Data & coverage (verified)

- Source: Hydromancer `hyperliquid-reservoir` HF snapshot (static,
  ends 2026-11-17), column-projected, coin-filtered at read.
- Final archive state: **fills 123/123, books 123/123, candles 123/123**
  day files for 2026-07-20..2026-11-17. The 8 initially timed-out files
  (fills 11-17; books 09-02/03/06, 10-08/09/13/14) were recovered by
  `retry_missing.py` — ≤2 attempts, 20-min cap, 4 parallel, no
  re-download of completed files.
- `coverage_audit.py` (coverage only): every candidate has **37/37
  usable test days** (fills>0 & books>0 & candles>0) and ≥10 usable
  train days with ≥100 fills → **all 9 eligible** (frozen in
  `cohort_eligible.csv`, per-day detail in `coverage_audit.csv`,
  `usable_days.csv`). MRNA usable from 2026-08-19 (listing).
- `book_minutes.parquet`: distinct book-covered minutes per coin —
  used to verify target windows (below).

## Gap-safety rules applied (pre-scoring, coverage-only)

1. **No silent zeros:** bins on non-usable days dropped BEFORE HAR
   computation → gaps cannot inject fake zero-vol into trailing RV.
2. **Forward-target coverage:** a bin is scored only if all 16 minutes
   `bin_end .. bin_end+15m` have book coverage — otherwise ffill'd mid
   would understate `fwd_rv_15m`. Cost: exactly **4 bins/name** dropped
   (the archive-end tail, 2026-11-17 23:40–23:55). Train bins dropped
   only where real book gaps exist (KIOXIA −23, others 0).
3. **HAR respects gaps:** computed on the usable-day-filtered frame.
4. **Identical rows:** XP and XPU scored on the same masked rows.
5. **Purge:** last train bin 2026-10-11 23:40; its 15-min label window
   ends exactly at test start → zero overlap. `nan_target_test = 0`.

## Results (locked test: 2026-10-12..2026-11-17, 37 days)

Test rows: **10,652 bins/name × 9 names = 95,868** per feature set.
Target: `fwd_rv_15m` = sqrt of summed squared 1-min mid log-returns over
the 15 min after each 5-min bin. XP = X+HAR+seasonality; XPU = XP+U.
Ridge α=10, StandardScaler fit on train only, per-name fit.

**Primary endpoint — equal-name relative MSE (XPU vs XP), negative = U helps:**

| block | rel MSE % | 95% CI | days/blocks |
|---|---|---|---|
| 1-day | **−1.470** | [−1.682, −1.200] | 37 |
| **3-day (primary)** | **−1.470** | [−1.630, −1.242] | 37 / ~13 |
| 5-day | **−1.470** | [−1.595, −1.278] | 37 / ~8 |

All three CIs exclude zero in the improving direction → **positive
result per the frozen decision rule.**

Per-name rel MSE % (all 9 negative):

| name | rel MSE % | name | rel MSE % |
|---|---|---|---|
| KIOXIA | **−5.02** | LITE | −1.05 |
| MRVL | −1.48 | COIN | −0.95 |
| CBRS | −1.42 | MSTR | −0.88 |
| SMSN | −1.34 | RKLB | −0.66 |
| MRNA | −0.43 | | |

Leave-one-out equal-name estimates: range **−1.03% (drop KIOXIA) to
−1.60% (drop MRNA)** — no single name drives the result; even without
the strongest name the effect remains ≈ −1.0%.

## Interpretation (bounded)

The wallet-activity recipe **generalizes across names**: adding U to
market features reduces 15-min RV forecast MSE by ~1.5% (equal-name)
on 9 names never used in development, on dates overlapping the original
study's test window. Magnitude is consistent with the workshop
17-name pooled estimate (−1.09%). This is a **cross-sectional
generalization** result on the same calendar period — it does not
address temporal stability or constitute a trading claim.

## Limitations / what could not be verified

- **Retrospective cohort selection** — names chosen with full-window
  volume metadata; eligibility freeze was coverage-only but cannot undo
  selection-on-volume. Names are large-caps/known perps; smaller or
  newly-listed names may differ.
- **Same test calendar as the original study** (Oct 12–Nov 17) —
  cross-name, not cross-time. No untouched-period confirmation.
- KIOXIA contributes disproportionately (−5.0%); LOO shows the pooled
  estimate is robust but per-name heterogeneity is real.
- `unverified_*` reservoir semantics (fill side pairing, book snapshot
  cadence ~1/min) inherited from the source dataset; WS-vs-reservoir
  equivalence remains untested (that's the collector workstream).
- One corrupt book row (MRNA 2026-08-19 13:42, empty ask side) was
  dropped in `build_features.py` — the only data-hygiene deviation from
  `features.py`; verified it is the sole invalid quote row across all
  9 names × 123 days, and without the fix MRNA's entire RV series is
  NaN (leading-NaN → cumsum propagation).
- Ridge-only, α=10 frozen; no nonlinear model, no QLIKE (near-zero
  variance-scale predictions make it unstable — same caveat as workshop).
- Bootstrap resamples calendar-day blocks common to all names; names
  with slightly different usable-day sets contribute only their
  available days within each block (documented, conservative).

## Reproduce

```
cd network_study/archival_new_names
bash run_all.sh        # extract->audit->book_minutes->features->bench->metrics
```

Artifacts: `out/preds_holdout.parquet` (held-out predictions),
`out/{pooled,per_name,loo,coverage}_holdout.csv`,
`coverage_audit.csv`, `usable_days.csv`, `cohort_eligible.csv`,
`book_minutes.parquet`, `protocol.md`, this memo.
