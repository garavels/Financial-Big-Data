# Results

Auditable headline numbers. All are **percent relative MSE change** —
negative = the added feature set improves the forecast — unless marked
otherwise. Intervals are 95% paired block-bootstrap CIs (block length and
seed noted per row). "Pooled" = single MSE over all test rows;
"equal-name" = mean of per-name relative MSE changes. "Matched" = rows
restricted to a common mask across compared specs; "native" = each spec's
own maximal valid rows. Every number below was checked against the cited
CSV; where a memo and CSV disagree, the CSV wins and the discrepancy is
flagged.

Sign conventions per contrast are stated in the row. Rows marked † are
**secondary/diagnostic**, not headline claims.

## 1. Original PoC (descriptive + first predictive pass)

Source artifacts: [`figures/network_study/`](../../figures/network_study/)
(`pool_pred.csv`, `boot_*.csv`, `placebo_compare.csv`, `pred_results_*.csv`),
full write-up in [REPORT.md](../../network_study/REPORT.md).

| Finding | Value | Source | Notes |
|---|---|---|---|
| Pooled RV gain, C=X+U+Z vs B=X+U (ridge) | −2.4% MSE, CI excl. 0 | `pool_pred.csv`, `boot_*` | Pooled; **inconclusive** — scrambled placebo Z reproduces it |
| `fwd_ret_5m` predictability | R² ≈ 0 everywhere (per-coin −0.025…+0.011) | `pred_results_*` | Returns unpredictable at 5-min horizon |
| Real-vs-placebo topology | Real better 6/17 coins, worse 3/17 | `placebo_compare.csv` | Per-coin, inconsistent sign |
| Market-state overlap (ARI, GMM) | 0.22–0.55 | `cluster_summary.csv` | Z states differ but partially redundant |

## 2. Workshop benchmark — 17 names, locked audit (2026-10-12→11-17)

Source: [`workshop_benchmark/out/pooled_full.csv`](../../network_study/workshop_benchmark/out/pooled_full.csv)
(pooled contrasts) and `out/per_name`/`metrics_full.csv` (per-asset).
Test: 37 days, 10,455 bins/asset, 177,735 pooled rows. 3-day block
bootstrap, seed 7, 500 reps. Ridge α=10 unless noted.

| Contrast (a vs b) | Model | Point | 95% CI | n_assets better | Aggregation |
|---|---|---|---|---|---|
| U vs X+ (`XPU` vs `XP`) | ridge | **−1.095%** | [−1.343, −0.787] | 16/17 | pooled |
| Z vs U (`XPZ` vs `XPU`) | ridge | −0.057% | [−0.302, +0.239] | 9/17 | pooled |
| realZ vs scrambledZ (`XPZ` vs `XPZS`) | ridge | −0.172% | [−0.316, −0.068] | — | pooled; **coin-driven**† |
| realZ vs scrambledZ | hgb | −1.43% | [−3.08, −0.05] | — | pooled; unstable per-asset† |
| U vs X+ | hgb | −1.44% | [−3.29, +0.92] | — | pooled† |
| persistence vs ridge-XPU | — | +33.5% worse | — | — | pooled |
| HAR-linear vs ridge-XP | — | +4.59% | — | — | pooled† |
| HGB-XP vs ridge-XP | — | +4.73% | — | — | pooled† |

† Real-vs-scrambled ridge gain concentrates in SKHX (−2.1%) and SNDK
(−1.0%); SPCX (+0.95%), CRCL (+0.33%), NBIS (+0.08%) favor the placebo —
i.e., pooled significance does not imply uniform topology value.
QLIKE computed but declared unstable — never used for claims.

## 3. Nine-new-name holdout (same Oct test dates — cross-name, not cross-time)

Source: [`archival_new_names/out/pooled_holdout.csv`](../../network_study/archival_new_names/out/pooled_holdout.csv),
[`per_name_holdout.csv`](../../network_study/archival_new_names/out/per_name_holdout.csv),
[`loo_holdout.csv`](../../network_study/archival_new_names/out/loo_holdout.csv).
9 names × 10,652 test bins = 95,868 rows; equal-name primary; 3-day block
bootstrap seed 7.

| Contrast | Point | 95% CI (1d / 3d / 5d) | Per-name range | LOO range |
|---|---|---|---|---|
| XPU vs XP, equal-name | **−1.470%** | [−1.682,−1.200] / [−1.630,−1.242] / [−1.595,−1.278] | all 9 negative; KIOXIA −5.02% … MRNA −0.43% | −1.03%…−1.60% |

## 4. Horizon robustness (same 9 names/dates; H ∈ {5,15,30,60} min)

Source: [`horizon_robustness/summary_horizons.csv`](../../network_study/archival_new_names/horizon_robustness/summary_horizons.csv)
(native rows; matched-sample values in `summary_horizons.csv` agree to
~0.005pp). 3-day block CI shown; all horizons' CIs exclude zero.

| Horizon | Native equal-name | 95% CI (3d) | Matched equal-name |
|---|---|---|---|
| 5 min | −1.490% | [−1.623, −1.256] | −1.494% |
| 15 min | −1.470% | [−1.607, −1.246] | −1.472% |
| 30 min | −1.161% | — | −1.162% |
| 60 min | −0.956% | [−1.174, −0.675] | −0.956% |

H15 reproduces §3's point estimate **bit-identically**
(−1.4696454044414542 in both CSVs) — parity gate passed.

## 5. Earlier-period replication (May train → June test)

**Use the corrected number.** Two artifacts disagree:

| Artifact | Train rows | Equal-name | 95% CI (3d) |
|---|---|---|---|
| `peer_factor_robustness/out/metrics_peer_june15.csv` row `A_native`/`A_U_vs_base` (**corrected**, May-only train mask) | bins ≥ 2026-05-01, label-safe | **+0.320744%** | [−0.587, +1.466] → **NULL** |
| `earlier_period_replication/out_early/pooled_early.csv` (`bench_early.py`, older) | included Apr 29–30 warmup bins as train rows | +0.326% | [−0.77, +1.44] → NULL |

Both agree on the verdict (null); the corrected figure is the one to cite.
Per-name: 14/15 negative but **SKHX +18.8%** degradation drives the sign;
LOO drop-SKHX → ≈ −0.99% ([`loo_early.csv`](../../network_study/earlier_period_replication/out_early/loo_early.csv)).
Test = 29 common days (2026-06-18 book file missing); SPCX/NBIS excluded
by listing dates. Retrospective — recipe was selected on Jul–Nov data.

## 6. Peer-volatility PCA + equal-weight control

Source: [`peer_factor_robustness/out/metrics_peer_{panel}.csv`](../../network_study/peer_factor_robustness/out/),
3-day block rows. F = PC1 of peer trailing-15m RV; FEW = equal-weight.

| Panel | Contrast | Point | 95% CI (3d) | Notes |
|---|---|---|---|---|
| june15 | F vs base (XP+F vs XP) | −1.411% | [−2.100, −0.652] | peer vol predicts |
| june15 | U vs base (A) | +0.321% | [−0.587, +1.466] | null (matches §5) |
| june15 | U given F (B) | +0.157% | [−0.705, +1.132] | null |
| june15 | D = B−A overlap | −0.164pp | [−0.402, +0.015] | ns |
| oct17 | F vs base | −1.589% | [−3.222, −0.309] | |
| oct17 | U vs base (A) | −1.049% | [−1.207, −0.824] | |
| oct17 | U given F (B) | −0.912% | [−1.032, −0.727] | |
| oct17 | D = B−A overlap | +0.137pp | [+0.028, +0.243] | **sig** — partial overlap |
| oct9 | F vs base (PC1) | −1.616% | [−2.538, −0.683] | |
| oct9 | F vs base (EW) | −2.076% | [−2.943, −1.234] | |
| oct9 | U vs base, native / matched | −1.470% / −1.438% | [−1.637,−1.242] / [−1.591,−1.184] | matched ≈ §3 |
| oct9 | U given F (B) | −1.018% | [−1.122, −0.851] | |
| oct9 | D = B−A overlap | +0.420pp | [+0.273, +0.531] | **sig** |

**Not independent evidence:** oct17 and oct9 share the same Oct test
dates; june15 is the only distinct calendar window, and it is null.

## 7. Tuned boosted-tree benchmark

Source: [`boosted_wallet_benchmark/out/metrics_tree_{panel}.csv`](../../network_study/boosted_wallet_benchmark/out/),
3-day block rows. Features XP+peer-PC1(±U); ridge α=10 vs tuned HGB
(leaf{7,15}×minleaf{50,150}, lr .05, 100 iters).

| Panel | Contrast | Point | 95% CI (3d) |
|---|---|---|---|
| june15 | T(tree,no-U) vs R(ridge,no-U) | **−24.742%** | [−29.739, −19.328] sig |
| oct17 | T vs R | −4.070% | [−16.748, +8.895] ns |
| oct9 | T vs R | −5.345% | [−16.054, +5.750] ns |
| june15 | TU vs T (U on tree) | +0.665% | [−0.200, +1.603] ns |
| oct17 | TU vs T | −0.575% | [−1.466, +0.320] ns |
| oct9 | TU vs T | +0.070% | [−0.884, +1.140] ns |
| oct17 | RU vs R (U on ridge) | −0.912% | [−1.032, −0.727] sig — identical to §6 B |
| oct9 | RU vs R | −1.018% | [−1.122, −0.851] sig — identical to §6 B |
| june15 | RU vs R | +0.157% | [−0.705, +1.132] ns — identical to §6 B |

U's linear-model gain is reproducible by a flexible learner from XP+F
alone → **U redundant for trees**; ridge+U numbers cross-validate §6
exactly (same point estimates to 7 decimals).

## 8. Underlying-stock pilot (cash-stock RV, variance units)

Source: [`cross_market_pilot/out/primary_results.csv`](../../network_study/cross_market_pilot/out/primary_results.csv).
C = cash+perp-market+perp-wallet-U; B = cash+perp-market; A = cash-only.
Asset-equal rel MSE, positive = worse; 14 test days, 5-day block CI.

| Contrast | Point | 95% CI (5d) | Per-asset (NVDA/TSLA/GOOGL) |
|---|---|---|---|
| C vs B (perp wallet features) | **+4.431% worse** | [+1.542, +4.772]¹ | +0.97% / +0.44% / **+11.89%** |
| B vs A (perp market features) | +8.167% worse | [+3.691, +16.456] | +1.25% / +0.04% / +23.21% |
| C vs A | +13.52% worse | [+6.676, +22.775] | — |

¹ 5-day CI [+1.54, +4.77] rests on only 3 blocks; 1-day block CI is
[+0.85, +8.21]. GOOGL drives the pooled effect (LOO drop-GOOGL → +0.70%).
Pooled MSE ordering: A < HAR < B < C < persistence. Perp-vs-cash
contemporaneous RV correlations 0.86/0.80/0.68 — high in-sample, no OOS
transfer.

## Cross-cutting cautions

- **October cohorts are not independent replications** of each other
  (§3 vs §6-oct9 vs §7-oct9 share test dates) and are retrospective
  relative to recipe selection.
- **June is the only distinct-calendar replication and it is null**
  (§5/§6-june15), driven by one name (SKHX).
- Intervals are pointwise; no multiplicity correction across the ~40
  contrasts reported here.
- Discrepancies flagged rather than resolved: §5's two June point
  estimates (+0.321% corrected vs +0.326% older); pilot protocol's
  `data/stocks/1m/` path vs actual `cross_market_pilot/data/` location;
  PoC's 2-bin purge (superseded by 3-bin in workshop benchmark).
