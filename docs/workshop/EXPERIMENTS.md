# Experiments

One entry per analysis, in rough chronological order. "Locked" means a
protocol/freeze file was written before scoring. All perp targets are
`fwd_rv_15m` (15-min forward realized volatility of 1-min book-mid log
returns, vol units) unless noted; all splits are chronological.
"Equal-name" = mean of per-name relative MSE changes; "pooled" = single
MSE over all rows. Sign convention: negative rel-MSE = the added feature
set helps.

---

## 1. Original PoC pipeline (incl. 5-min return test)

- **Question.** Does trader network topology Z add information beyond
  market microstructure X and wallet activity U — descriptively (market
  states) and predictively (returns, volatility)?
- **Inputs.** `fills`/`books`/`candles` for the original 17 `xyz:` perps,
  2026-07-18→11-17; 5-min bins; X (10 cols), U (11), Z (11).
- **Target / horizon.** `fwd_ret_5m` (next-5-min mid log return) and
  `fwd_rv_15m` (next-15-min RV); forecast origin = bin end.
- **Train / val / test.** Chronological 70/30 per coin (test ≈
  2026-10-12→11-17); ridge α=10, train-only scalers; diagonal GMM K by
  train BIC; paired 1-day-block bootstrap (500 reps). No frozen protocol —
  exploratory PoC.
- **Comparison.** Nested sets A=X, B=X+U, C=X+U+Z; direct-feature ridge
  and GMM-posterior ridge; counterparty-scrambled placebo Z.
- **Outcome.** Returns: R² ≈ 0 or negative everywhere (per-coin range
  −0.025…+0.011; pooled ≈ 0) — **no 5-min return predictability**.
  RV: C beats B on 15/17 coins, pooled C−B = −2.4% MSE with CI excluding
  zero; placebo Z reproduces the pooled gain (real ≈ scrambled at R²
  0.500). Descriptively, Z is partially redundant (mean R² of Z on X+U =
  0.15–0.34) and produces different market states (ARI 0.22–0.55).
  Verdict: **inconclusive** — activity-structure gain yes, genuine
  topology not confirmed.
- **Caveats.** 2-bin purge where 3 was correct (minor leak, fixed in the
  workshop benchmark); retrospective; single placebo seed (0, shared
  across coins); linear ridge + diagonal GMM only.
- **Links.** [REPORT.md](../../network_study/REPORT.md),
  [validation_summary.md](../../network_study/validation_summary.md),
  scripts [`extract.py`](../../network_study/extract.py),
  [`features.py`](../../network_study/features.py),
  [`cluster.py`](../../network_study/cluster.py),
  [`predict.py`](../../network_study/predict.py),
  [`pool.py`](../../network_study/pool.py),
  [`run_all.sh`](../../network_study/run_all.sh); figures/CSVs in
  [`figures/network_study/`](../../figures/network_study/)
  (`pred_results_*`, `boot_*`, `pool_pred*.csv`, `placebo_compare.csv`,
  `cluster_summary.csv`).

## 2. Workshop benchmark — 17-name locked audit

- **Question.** Under a corrected, locked spec, does wallet activity (U)
  help, does real topology (Z) add beyond U, and does *actual trading
  relationship* structure beat *shuffled* counterparty pairing?
- **Inputs.** Same cached `features_*.parquet` (+ `_placebo`) as §1;
  XP = X + HAR trailing RV (15m/1h/24h) + time-of-day harmonics;
  XPU = XP+U; XPZ = XPU+real Z; XPZS = XPU+placebo Z.
- **Target / horizon.** `fwd_rv_15m` only.
- **Train / val / test.** Locked test = last 30% chronological
  (2026-10-12→11-17, 37 days, 10,455 bins/asset, 177,735 pooled rows);
  train purged by **3 bins** (label overlap); expanding 4-fold CV inside
  train as diagnostic; scalers fit on train only. Spec frozen in
  [`audit_protocol.md`](../../network_study/workshop_benchmark/audit_protocol.md)
  before scoring; retrospective (same test dates as §1).
- **Comparison.** Models: persistence, HAR-linear ridge, ridge α=10,
  fixed-param HistGradientBoosting. Contrasts: U-vs-X+, Z-vs-U,
  realZ-vs-scrambledZ; percent-MSE with paired common-day block bootstrap
  (500 reps, seed 7); QLIKE secondary (flagged unstable).
- **Outcome.** U helps: ridge −1.09% pooled MSE [−1.34, −0.79], 16/17
  assets. Z-vs-U ≈ 0 (−0.06% [−0.30, +0.24], 9/17). Real-vs-scrambled:
  −0.17% [−0.32, −0.07] pooled but coin-driven (SKHX −2.1%, SNDK −1.0%
  favor real; SPCX +0.95%, CRCL +0.33%, NBIS +0.08% favor placebo);
  HGB −1.43% [−3.08, −0.05] unstable per-asset. Persistence +33.5% worse;
  HAR-linear +4.59%; HGB-on-XP +4.73% vs ridge. Audit found and fixed the
  §1 purge leak; placebo invariants verified
  (`z_nnodes` identical 17/17, X/U columns identical).
- **Caveats.** Retrospective test dates; single placebo seed; HGB params
  fixed a priori; placebo preserves marginals not per-wallet notionals.
- **Links.** [`workshop_benchmark/`](../../network_study/workshop_benchmark/):
  [audit_protocol.md](../../network_study/workshop_benchmark/audit_protocol.md),
  [memo.md](../../network_study/workshop_benchmark/memo.md),
  [`bench.py`](../../network_study/workshop_benchmark/bench.py),
  [`metrics.py`](../../network_study/workshop_benchmark/metrics.py),
  [`placebo_check.py`](../../network_study/workshop_benchmark/placebo_check.py),
  [`run_all.sh`](../../network_study/workshop_benchmark/run_all.sh);
  outputs `out/{metrics,pooled,pooled_qlike,coverage,cv}_full.csv`,
  `placebo_detail_*.csv`, `placebo_margin_check.csv`, `preds_full.parquet`.

## 3. Archival nine-new-name holdout

- **Question.** Does the frozen wallet-activity recipe (XP→XPU) generalize
  to `xyz:` equity perps never used in development? Cross-name holdout —
  explicitly *not* a new calendar period.
- **Inputs.** Fresh extraction for SMSN, MSTR, MRVL, MRNA, CBRS, KIOXIA,
  COIN, LITE, RKLB (same reservoir window); X/U features + `fwd_rv_15m`;
  no topology.
- **Train / test.** Per-name chronological split on common dates: train
  bins < 2026-10-12, test 2026-10-12→11-17 (37 days); ridge α=10,
  train-only scaler, per-name fit; 15-min label purge at boundary;
  book-minute coverage masks (16-min forward window must be covered).
- **Comparison.** XP vs XPU on identical rows; equal-name relative MSE
  primary; paired moving-block bootstrap over common UTC days (1/3/5-day
  blocks, 3-day primary, seed 7, 500 reps); leave-one-name-out.
- **Outcome.** **Positive per frozen rule**: equal-name −1.470% MSE, all
  three block CIs exclude zero; all 9 per-name effects negative
  (KIOXIA −5.02% largest; MRNA −0.43% smallest); LOO range −1.03%…−1.60%.
- **Caveats.** Retrospective cohort selection (names picked with
  full-window volume metadata); same test calendar as §2 — cross-sectional
  generalization only; MRNA starts 2026-08-19; ridge-only, MSE-only.
- **Links.** [`archival_new_names/`](../../network_study/archival_new_names/):
  [protocol.md](../../network_study/archival_new_names/protocol.md),
  [memo.md](../../network_study/archival_new_names/memo.md),
  [`extract9.py`](../../network_study/archival_new_names/extract9.py),
  [`coverage_audit.py`](../../network_study/archival_new_names/coverage_audit.py),
  [`build_features.py`](../../network_study/archival_new_names/build_features.py),
  [`bench_holdout.py`](../../network_study/archival_new_names/bench_holdout.py),
  [`metrics_holdout.py`](../../network_study/archival_new_names/metrics_holdout.py),
  [`run_all.sh`](../../network_study/archival_new_names/run_all.sh);
  outputs `out/{pooled,per_name,loo,coverage}_holdout.csv`,
  `cohort_eligible.csv`, `coverage_audit.csv`, `usable_days.csv`,
  `book_minutes.parquet`, `preds_holdout.parquet`.

## 4. Horizon robustness (5–60 min)

- **Question.** Is the §3 wallet-activity gain a 15-minute artifact?
- **Inputs/design.** Same 9 names, same test dates, same XP/XPU recipe;
  targets `fwd_rv_H` for H ∈ {5, 15, 30, 60} min computed with the exact
  `features.targets()` convention. Two analyses: **native** (each horizon's
  own maximal valid rows, horizon-appropriate purge) and **matched**
  (common masks, strictest 60-min purge). Spec frozen in
  [`freeze.md`](../../network_study/archival_new_names/horizon_robustness/freeze.md)
  before scoring.
- **Verification gates (all passed).** Unit endpoint checks; regenerated
  `fwd_rv_15m` bit-identical to stored column; native-H15 predictions
  reproduce `preds_holdout.parquet` exactly.
- **Outcome.** Native equal-name rel MSE: H5 −1.490%, H15 −1.470% (primary,
  reproduces §3 point estimate), H30 −1.161%, H60 −0.956% — all CIs
  exclude zero at every horizon; matched sample agrees (−1.494/−1.472/
  −1.162/−0.956). Effect decays monotonically; secondary cross-horizon
  diffs: H30−H15 = +0.31pp, H60−H15 = +0.50pp (both CIs exclude zero).
- **Caveats.** Same retrospective cohort/calendar — robustness statement
  about the 15-min result, not a new primary claim; pointwise CIs only.
- **Links.** [`horizon_robustness/`](../../network_study/archival_new_names/horizon_robustness/):
  [freeze.md](../../network_study/archival_new_names/horizon_robustness/freeze.md),
  [memo.md](../../network_study/archival_new_names/horizon_robustness/memo.md),
  [`horizon_targets.py`](../../network_study/archival_new_names/horizon_robustness/horizon_targets.py),
  [`bench_horizons.py`](../../network_study/archival_new_names/horizon_robustness/bench_horizons.py),
  [`metrics_horizons.py`](../../network_study/archival_new_names/horizon_robustness/metrics_horizons.py),
  [`run_all.sh`](../../network_study/archival_new_names/horizon_robustness/run_all.sh);
  outputs `summary_horizons.csv`, `per_name_horizons.csv`,
  `bootstrap_horizons.csv`, `loo_horizons.csv`, `horizon_diffs.csv`,
  `parity_15m.csv`, `targets_parity.csv`, `coverage_horizons.csv`.

## 5. Earlier-period replication (May train → June test)

- **Question.** Does the XP-vs-XPU wallet-activity result replicate on an
  *earlier* calendar window? Retrospective robustness — the recipe was
  selected on Jul–Nov data.
- **Inputs.** Original-17 names; fresh extraction fills 2026-04-29→06-30,
  books/candles →07-01; X/U features + `fwd_rv_15m`; no topology.
- **Train / test.** Train bins ≥ 2026-05-01 with `bin_end+15m ≤
  2026-06-01` (Apr 29–30 warmup allowed for lags/HAR only — the corrected
  mask); test 2026-06-01→06-30 on 29 common dates (2026-06-18 book file
  missing). Ridge α=10 per name.
- **Comparison.** XP vs XPU, equal-name rel MSE; paired contiguous-day
  block bootstrap (1/3/5-day, 3-day primary, seed 7, 500 draws); LOO.
- **Outcome.** **NULL/mixed**: equal-name +0.32% MSE, all CIs include
  zero. Per-name 14/15 negative but SKHX = **+18.8%** degradation;
  dropping SKHX → −0.99%. Peer-factor panel reproduces with corrected
  rows: A_native = +0.320744% [−0.59, +1.47] (3-day). The earlier
  standalone bench reported +0.326% [−0.77, +1.44] — it included Apr
  29–30 warmup bins as train rows; see RESULTS.md discrepancy note.
- **Caveats.** Retrospective recipe; SPCX/NBIS excluded by listing dates;
  29 effective days; single seed; SKHX dominates the equal-name mean.
- **Links.** [`earlier_period_replication/`](../../network_study/earlier_period_replication/):
  [protocol.md](../../network_study/earlier_period_replication/protocol.md),
  [memo.md](../../network_study/earlier_period_replication/memo.md),
  [`LAUNCH_MANIFEST_early.json`](../../network_study/earlier_period_replication/LAUNCH_MANIFEST_early.json),
  [`extract_early.py`](../../network_study/earlier_period_replication/extract_early.py),
  [`coverage_early.py`](../../network_study/earlier_period_replication/coverage_early.py),
  [`build_features_early.py`](../../network_study/earlier_period_replication/build_features_early.py),
  [`bench_early.py`](../../network_study/earlier_period_replication/bench_early.py),
  [`metrics_early.py`](../../network_study/earlier_period_replication/metrics_early.py),
  [`run_all.sh`](../../network_study/earlier_period_replication/run_all.sh);
  outputs `out_early/{pooled,per_name,loo,coverage}_early*.csv`,
  `cohort_eligible_early.csv`, `common_dates.csv`, `probe_early.csv`.

## 6. Peer-volatility PCA + equal-weight control

- **Question.** Is the U gain just a common equity-perp volatility factor
  in disguise? Does a peer-volatility factor itself predict, and does U
  survive controlling for it?
- **Inputs/design.** Three separate panels — june15 (15 names, May-train/
  June-test), oct17 (17 names, Oct test), oct9 (9 names, Oct test). Peer
  factor F = PC1 of train-standardized trailing-15m peer RV
  (`rv15 = sqrt` of last-3-bin `x_rv²` sum, causal); peer set = all other
  panel names, target excluded; loadings frozen on common train rows G.
  Equal-weight variant FEW = mean of standardized peer RVs. Six ridge
  models per name (XP, XP+U, XP+F, XP+F+U, +EW twins). Frozen in
  [`protocol_peer.md`](../../network_study/peer_factor_robustness/protocol_peer.md).
- **Train / test.** Same splits as source panels; matched rows require F
  finite; native rows reproduce the un-factored benchmark.
- **Outcome.** Peer vol is a real predictor: F alone −1.41% (june),
  −1.59% (oct17), −1.62% PC1 / −2.08% EW (oct9), all CIs excluding zero.
  Controlling for F shrinks U's gain: oct17 −1.05%→−0.91% (D=+0.14pp,
  CI excl 0); oct9 −1.44%→−1.02% matched (D=+0.42pp, CI excl 0); june
  stays null (+0.32%→+0.16%, D=−0.16pp ns). June SKHX U-degradation
  persists with F (+14.6%) — name-specific, not peer-vol.
  Reproduction checks: june A_native = +0.320744% exact; oct9 native
  −1.470% ≈ §3.
- **Caveats.** Retrospective; oct17/oct9 **share identical test dates** —
  not independent evidence; oct9 matched train ~15.4k rows vs 24.2k
  native (MRNA peer coverage); ridge-only; descriptive PCA diagnostics
  (PC1 share ~62–73%, split-half stability ~0.98–0.999).
- **Links.** [`peer_factor_robustness/`](../../network_study/peer_factor_robustness/):
  [protocol_peer.md](../../network_study/peer_factor_robustness/protocol_peer.md),
  [memo_peer.md](../../network_study/peer_factor_robustness/memo_peer.md),
  [`peer_lib.py`](../../network_study/peer_factor_robustness/peer_lib.py),
  [`freeze_peer.py`](../../network_study/peer_factor_robustness/freeze_peer.py),
  [`score_peer.py`](../../network_study/peer_factor_robustness/score_peer.py),
  [`metrics_peer.py`](../../network_study/peer_factor_robustness/metrics_peer.py),
  [`run_all.sh`](../../network_study/peer_factor_robustness/run_all.sh);
  outputs `peer_fit_{panel}.pkl`, `common_dates_{panel}.csv`,
  `eigen_peer_{panel}.csv`, `out/{metrics,per_name,loo,nat_vs_matched}_peer_{panel}.csv`,
  `out/preds_peer_{panel}.parquet`.

## 7. Tuned boosted-tree benchmark

- **Question.** Does a small tuned gradient-boosted tree beat per-name
  ridge on XP+peer-PC1, and does own-wallet U help the tree?
- **Inputs/design.** Reuses §6 matched rows and frozen peer fits verbatim.
  Features: XP_COLS + `peer_f1` (PC1), ±U_COLS; same `transform()`.
  Learners: ridge α=10 vs HistGradientBoostingRegressor, frozen 2×2 grid
  (max_leaf_nodes {7,15} × min_samples_leaf {50,150}, lr 0.05, 100 iters,
  no early stop, seed 0). Tuning on a label-safe validation block (last
  ~20% of pretest: june May25–31; oct Sep25–Oct11) with peer PCA refit
  pre-validation; test touched once. Frozen in
  [`protocol_tree.md`](../../network_study/boosted_wallet_benchmark/protocol_tree.md).
- **Outcome.** Trees ≫ ridge on no-U features: T_vs_R = −24.74%
  [−29.74, −19.33] in june (CI excludes 0); −4.07% [−16.75, +8.90] oct17
  and −5.35% [−16.05, +5.75] oct9 (ns, wide CIs). **U does not improve
  the tree**: TU_vs_T = +0.67 / −0.58 / +0.07, all CIs include zero —
  consistent with U's linear-model gain being extractable from XP+F by a
  flexible learner. Ridge+U still helps (RU_vs_R reproduces §6 B exactly).
- **Caveats.** Retrospective; tiny grid, single seed; val block is
  in-sample-period tuning; oct panels share test dates; MSE-only.
- **Links.** [`boosted_wallet_benchmark/`](../../network_study/boosted_wallet_benchmark/):
  [protocol_tree.md](../../network_study/boosted_wallet_benchmark/protocol_tree.md),
  [memo_tree.md](../../network_study/boosted_wallet_benchmark/memo_tree.md),
  [`run_tree.py`](../../network_study/boosted_wallet_benchmark/run_tree.py),
  [`tree_lib.py`](../../network_study/boosted_wallet_benchmark/tree_lib.py),
  [`metrics_tree.py`](../../network_study/boosted_wallet_benchmark/metrics_tree.py),
  [`run_all.sh`](../../network_study/boosted_wallet_benchmark/run_all.sh);
  outputs `out/{metrics,per_name,loo}_tree_{panel}.csv`,
  `val_crit_{panel}.csv`, `preds_tree_{panel}.parquet`, `run_tree.log`.

## 8. Underlying-stock pilot

- **Question.** Do perp market/wallet features improve forecasts of the
  *underlying cash stock's* next-15-min realized variance?
- **Inputs.** Cash 1m bars (NVDA/TSLA/GOOGL, `syncster-data` HF parquet,
  SHA256 in `source_audit.csv`) + cached perp features; origins on a
  5-min grid 14:35–19:45 UTC (63/day), US regular sessions only;
  2026-07-20→10-23, 69 sessions, 12,978 rows (TSLA loses one incomplete
  session). Timing audited: bar `ts` = open time; all inputs known at T.
- **Target / horizon.** Cash next-15-min **realized variance** (Σ squared
  1-min log returns) — variance units, not vol.
- **Train / val / test.** 41/14/14 trading days chronological; ridge vs
  HGB tuned on train→val only; family selected on B-validation; frozen
  holdout scored once. Feature sets: A=cash-only, B=+perp market/basis,
  C=+perp wallet U (no Z).
- **Comparison.** Primary: asset-equal C-vs-B rel MSE, paired common-day
  block bootstrap (1/5-day).
- **Outcome.** **Negative**: C_vs_B = **+4.43%** [+0.85, +8.21] — perp
  wallet features made cash-vol forecasts *worse* (GOOGL +11.9% drives;
  LOO drop-GOOGL → +0.70%). B_vs_A = +8.17% [+3.65, +15.32] also worse.
  Pooled MSE: A < HAR < B < C < persistence. Perp-vs-cash contemporaneous
  RV correlation is high (0.86/0.80/0.68) yet did not transfer OOS.
- **Caveats.** 3 names × 14 test days; retrospective; ridge won family
  selection on val; 5-day CI rests on 3 blocks; no multiplicity
  correction; cannot rule out longer windows/pooled models reversing sign.
- **Links.** [`cross_market_pilot/`](../../network_study/cross_market_pilot/):
  [protocol.md](../../network_study/cross_market_pilot/protocol.md),
  [memo.md](../../network_study/cross_market_pilot/memo.md),
  [`pilot.py`](../../network_study/cross_market_pilot/pilot.py),
  [`analyze.py`](../../network_study/cross_market_pilot/analyze.py),
  [`run_all.sh`](../../network_study/cross_market_pilot/run_all.sh);
  outputs `out/{primary_results,diagnostics,tuning_log,loo,
  per_asset_mse,coverage,source_audit}.csv`, `panel.parquet`,
  `holdout_preds.parquet`, `data/*_1m.parquet`.

## 9. Fresh-perp replication & prospective collector

- **Question.** Can the study be replicated on data after 2026-11-17, and
  how long must we accrue before scoring has power?
- **Status.** Feasibility + power **done**; collector **built and
  qualification-run**; **no post-window scoring yet** — blocked on
  accrual.
- **Findings.** Reservoir is a static snapshot ending 2026-11-17 (verified
  via HF API); no free bulk wallet-known fills source exists;
  retroactive replication impossible. HL WebSocket `trades` channel
  verified live to carry both wallet addresses → prospective replication
  feasible at zero cost via the `hlcol` collector (26-name union universe,
  pseudonymized addresses, UTC-partitioned parquet, dedup, gap/stale
  tracking, disk caps). Power analysis on the 37-day workshop test window:
  the binding Z-vs-U 1%-MSE contrast needs ~45 days (5-day blocks) to 90
  days (1-day) for a 0.5% half-CI → recommended accrual **≥60 trading
  days**. Secondary top-25 cohort frozen (`cohort_top25.csv`).
- **Collector validation.** Unit tests pass; bounded smokes verified
  WS-vs-candle agreement exact on covered minutes; `users[]` ordering and
  `side` semantics flagged `unverified_*`; 48-h qualification run launched
  2026-12-03 (manifest + runbook + post-run `qualify` gate in
  `collector/`).
- **Caveats.** WS schema ≠ reservoir schema → `trades_ws_only` named
  variant, not a silent substitute; Mac sleep loses WS prints (flagged as
  gaps); l2Book cadence SLA unknown.
- **Links.** [`fresh_perp_replication/`](../../network_study/fresh_perp_replication/):
  [protocol.md](../../network_study/fresh_perp_replication/protocol.md),
  [feasibility_report.md](../../network_study/fresh_perp_replication/feasibility_report.md),
  [`power.py`](../../network_study/fresh_perp_replication/power.py),
  [`cohort.py`](../../network_study/fresh_perp_replication/cohort.py),
  [`screen_notional.py`](../../network_study/fresh_perp_replication/screen_notional.py),
  [`run_all.sh`](../../network_study/fresh_perp_replication/run_all.sh);
  collector [`hlcol/`](../../network_study/fresh_perp_replication/collector/hlcol/),
  [RUNBOOK_qual48h.md](../../network_study/fresh_perp_replication/collector/RUNBOOK_qual48h.md),
  [VALIDATION_MEMO.md](../../network_study/fresh_perp_replication/collector/VALIDATION_MEMO.md),
  [LAUNCH_MANIFEST_qual48h.json](../../network_study/fresh_perp_replication/collector/LAUNCH_MANIFEST_qual48h.json);
  outputs `out/{power_curve,cohort_top25,cohort_classified,
  cohort_exclusions,notional_rank_all}.csv`, `daily_notional_30d.parquet`.

## 10. Ideas discussed but not tested

No artifacts exist for these — listed so the record distinguishes "ran"
from "talked about":

- **Options strategy** — an options-based expression of the volatility /
  network signal was discussed; no protocol, code, or results exist in the
  repo.
- **Overnight/weekend trade value** — perp fills exist ~24/7 (12.5%
  weekend share) but no experiment isolated overnight-session predictive
  value; `us_open` is only a coarse control.
- **Nonlinear topology × state interactions** — flagged as unexplored in
  REPORT.md §6 (only linear ridge + diagonal GMM were run; §7's tree used
  XP+F, not raw Z topology).
- **Per-wallet-notional-preserving placebo** — current scramble preserves
  marginals but not per-wallet volume pairing; a stricter placebo was
  never built.
- **`trades_ws_only` degraded variant** — named in the fresh-replication
  protocol as an explicit non-substitute; never scored.
- **Prospective post-2026-11-17 scoring** — blocked on ≥60-day WS accrual.
- **SKHY vs SKHX dedup** — probable duplicate flagged in cohort screening;
  never resolved.
- **QLIKE as a primary metric** — computed but declared unstable
  (near-zero variance-scale predictions dominate); never used for claims.
