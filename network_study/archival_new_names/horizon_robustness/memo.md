# Memo — horizon robustness addendum

Date: 2026-12-05. Spec frozen in `freeze.md` before scoring. The
published 15-minute result (`../memo.md`, `../out/`) remains primary
and was not overwritten. Local data only; no downloads.

## Verification gates — all passed

- **Unit check** (`test_targets.py`): hand-computed endpoint cases +
  degenerate H=0 + exact parity vs `features.targets` at H=15
  (max|diff| = 0.0).
- **Target parity**: regenerated `fwd_rv_15m` equals the stored column
  exactly for all 9 names (max|diff| = 0.0, `targets_parity.csv`).
- **Prediction parity** (`parity.py`): native H=15 XP/XPU predictions
  reproduce `../out/preds_holdout.parquet` **bit-for-bit** — same
  10,652 rows/name/set, max|Δpred| = 0, max|Δy| = 0, identical MSE
  (`parity_15m.csv`). No mismatch to explain.
- **Purge**: per-horizon `bin_end + H <= 2026-10-12 00:00 UTC`; last
  train bins 23:50 / 23:40 / 23:25 / 22:55 for H=5/15/30/60 (H=15
  reproduces the original boundary). Matched sample uses the strictest
  60m purge for all horizons.
- **Coverage**: window `[bin_end, bin_end+H]` must be fully
  book-covered (H+1 minute stamps); archive-end tail excluded.
  Test origins: native 10,654 / 10,652 / 10,649 / 10,643 per name;
  matched = 10,643 for every horizon (identical origin set).
- **Feature availability**: unchanged backward-looking construction
  (same `bench_holdout.build_frame`/`transform` code path); forecast
  origin = bin end; HAR/trailing controls identical.

## Results — equal-name rel MSE %, XPU vs XP (neg = wallet activity helps)

Native horizon samples (each horizon's own maximal valid rows):

| H | rel MSE % | 95% CI (3-day blocks) | test bins/name |
|---|---|---|---|
| 5m | **−1.490** | [−1.623, −1.256] | 10,654 |
| **15m (primary)** | **−1.470** | [−1.607, −1.246] | 10,652 |
| 30m | **−1.161** | [−1.293, −0.922] | 10,649 |
| 60m | **−0.956** | [−1.174, −0.675] | 10,643 |

1-day and 5-day block sensitivities: all four horizons keep CIs
excluding zero in the improving direction (see `summary_horizons.csv`).

Matched-origin comparison (common masks, strictest 60m purge, all
horizons valid): −1.494 / −1.472 / −1.162 / −0.956 — conclusions
identical to native; per-name counts in `coverage_horizons.csv`.

Per-name: every name×horizon cell is negative (see
`per_name_horizons.csv`); KIOXIA remains the largest contributor at
every horizon; LOO ranges stay negative throughout
(`loo_horizons.csv`).

Secondary cross-horizon diffs (same bootstrap draws, pointwise;
`horizon_diffs.csv`): H5−H15 = −0.02% [−0.12, +0.10] (indistinguishable);
H30−H15 = +0.31% [+0.19, +0.43]; H60−H15 = +0.50% [+0.27, +0.72]
(longer horizons significantly weaker — expected as RV becomes more
persistent and less predictable from activity).

## Interpretation (bounded)

The wallet-activity improvement is **not a 15-minute artifact**: it
replicates at 5, 30 and 60 minutes on the same names/dates, with all
intervals excluding zero. The effect is largest at short horizons and
decays monotonically — consistent with activity features carrying
near-term volatility information that mean-reverts into the trailing
controls at longer horizons. This is a **robustness statement about
the primary 15m result**, not a new primary claim and not a statement
about which horizon is "best" for any downstream use.

## Limitations

- Same retrospective cohort and same test calendar as the primary
  result — cross-name/cross-horizon robustness only, no new period.
- Native samples differ slightly across horizons (coverage-driven);
  matched sample resolves comparability and agrees.
- Bootstrap CIs are pointwise per horizon; cross-horizon diffs are
  secondary and were not multiplicity-adjusted (reported, not tested).
- Ridge α=10 frozen throughout; no nonlinear check at other horizons.
- QLIKE not reported (same near-zero-prediction instability as the
  15m study).

## Reproduce

```
cd network_study/archival_new_names/horizon_robustness
bash run_all.sh    # unit checks -> targets -> bench -> parity -> metrics
```

Artifacts: `targets_horizons.parquet`, `targets_parity.csv`,
`preds_native.parquet`, `preds_matched.parquet`,
`coverage_horizons.csv`, `parity_15m.csv`, `summary_horizons.csv`,
`per_name_horizons.csv`, `bootstrap_horizons.csv`, `loo_horizons.csv`,
`horizon_diffs.csv`, `freeze.md`, this memo.
