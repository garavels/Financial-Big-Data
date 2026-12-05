# Workshop benchmark — result memo

Date: 2026-12-03. Target: `fwd_rv_15m` (15-min forward realized
volatility, vol units). 17 equity perps, 34,848 bins/coin; locked test
= last 30% chronological (2026-10-12 → 2026-11-17, 37 days,
10,455 bins/asset, 177,735 pooled rows, 0 NaN targets, ≤11 zero-RV
bins/asset). Retrospective: same split dates as prior study.
Spec locked in `audit_protocol.md` before scoring.

## Headline numbers (pooled %MSE diff, paired day-block bootstrap, 500 reps)

Negative = first model better. `keyA vs keyB` = 100·(MSE_A−MSE_B)/MSE_B.

| comparison | model | pooled | 95% CI | assets better |
|---|---|---|---|---|
| U vs X+ (XPU−XP) | ridge | **−1.09%** | [−1.34, −0.79] | 16/17 |
| Z vs U (XPZ−XPU) | ridge | −0.06% | [−0.30, +0.24] | 9/17 |
| realZ vs scramZ (XPZ−XPZS) | ridge | **−0.17%** | [−0.32, −0.07] | 11/17 |
| U vs X+ | hgb | −1.44% | [−3.29, +0.92] | 13/17 |
| Z vs U | hgb | +0.06% | [−2.31, +1.90] | 6/17 |
| realZ vs scramZ | hgb | −1.43% | [−3.08, −0.05] | 9/17 |
| persistence vs ridge XP | — | +33.5% | [+27.8, +37.9] | 0/17 |
| HAR-linear vs ridge XP | — | +4.59% | [+3.85, +5.42] | 0/17 |
| hgb XP vs ridge XP | — | +4.73% | [−5.88, +15.6] | 6/17 |

## Findings

1. **Wallet activity (U) helps — confirmed.** Adding U to market+HAR
   cuts pooled MSE ~1.1% under ridge, CI excludes zero, consistent
   across 16/17 assets (per-asset −0.3% to −2.6%). This replicates the
   original B>A result under stricter controls (3-bin purge, no test
   tuning).

2. **Real topology adds ~nothing beyond U.** XPZ vs XPU: −0.06% pooled,
   CI includes zero, coin split 9/17. The original study's "Z helps"
   (C>B ≈ −2.4%) was largely U-type activity information packaged inside
   network aggregates — once U is controlled for, the marginal topology
   contribution is negligible.

3. **Real vs scrambled Z: tiny pooled edge, not robust.** Real topology
   edges scrambled by −0.17% pooled (CI excludes 0) — but driven by a
   few coins: SKHX −2.1%, SNDK −1.0% favor real; SPCX +0.95%, CRCL
   +0.33%, NBIS +0.08% favor placebo. HGB's larger −1.43% has an
   unstable per-asset spread (−9.9% to +4.0%). Single placebo seed;
   cannot rule out seed-specific artifacts.

4. **Model choice matters more than features.** Ridge beats HGB on XP
   (+4.7% worse for HGB, wide CI); HGB's Z-vs-scramble "win" does not
   survive per-asset inspection. HAR-linear alone is +4.6% worse than
   full X+HAR ridge; persistence +33.5% worse — the X+HAR block itself
   is doing real work.

5. **QLIKE caveat.** Variance-scale QLIKE is dominated by near-zero
   predictions on spike bins (values ~1e3–1e7); ranking unstable
   (har_lin lowest despite worst-MSE-after-persistence). Treat as
   directional only; MSE remains primary.

## Audit outcome

- **One real leak found & fixed**: original dropped 2 train bins before
  the 15-min-target split; correct purge is 3 (label spans 3×5-min
  bins). Effect on original deltas: negligible but corrected here.
- Placebo invariants verified empirically: X+U columns identical
  real-vs-placebo on 17/17 coins; `z_nnodes` identical 17/17; all other
  Z cols differ. Scramble preserves trades/window/notional multiset/
  buyer+seller address multisets; destroys edge pairing; per-wallet
  notionals only preserved in aggregate; no future data (trailing
  window, seeded rng).
- Fit-only transforms, pooled scaling, timestamp alignment: clean.

## Limitations / unverified

- **Retrospective**: test dates previously inspected; no untouched-data
  confirmation. Inference applies to this observed sample only.
- **Single placebo seed** (seed 0, shared across coins); extra seeds
  would require rebuilding Z from `trades_*.parquet` (~hours) — not done.
- HGB hyperparameters fixed a priori (no tuning anywhere, by design).
- Placebo does not preserve per-wallet notional totals — "scrambled"
  retains node-level activity but reshuffles wallet-volume pairing.
- No claim of tradeable signal; 15-min RV forecasting only.

## Files

- `audit_protocol.md` — locked spec + audit findings
- `bench.py`, `metrics.py`, `placebo_check.py`, `run_all.sh`
- `out/preds_full.parquet`, `metrics_full.csv`, `pooled_full.csv`,
  `pooled_qlike_full.csv`, `coverage_full.csv`, `cv_full.csv`,
  `placebo_margin_check.csv`, `placebo_detail_*.csv`
