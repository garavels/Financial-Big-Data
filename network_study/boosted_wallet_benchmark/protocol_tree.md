# Protocol — boosted-wallet benchmark (FROZEN before scoring)

Date: 2026-12-05. Local cache only; retrospective; no SOTA claim.
Question: does a small tuned gradient-boosted tree beat per-name
ridge on XP+peer-PC1, and does own-wallet U help the tree?

## Panels / rows (reused verbatim from peer_factor_robustness)

- june15 (15 names, May1+ train rows only, Apr29–30 warmup lags),
  oct17 (17 names), oct9 (9 names) — separate panels, never pooled.
- Test rows = peer-study MATCHED test rows (F_pc1 finite, cov_ok,
  common dates) — identical paired rows across all learners.
- Train rows for final fit = matched pretest rows (incl. val block).
- Target fwd_rv_15m, 5-min grid, ridge alpha=10, transform() identical.

## Features

- Base: XP_COLS (X+HAR+season) + peer_f1 (PC1 from peer_factor_robustness
  peer_fit_*.pkl, frozen on full pretest G).
- +U variant adds U_COLS. Trees and ridge see the SAME transformed
  matrix (transform(): log1p skewed cols, NaN->0).

## Learners

- Ridge: sklearn Ridge alpha=10, StandardScaler fit on train rows only.
- Tree: HistGradientBoostingRegressor, grid FROZEN:
  max_leaf_nodes {7,15} x min_samples_leaf {50,150},
  learning_rate=0.05, max_iter=100, early_stopping=False,
  l2_regularization=0, random_state=0. 4 combos per variant.

## Validation / tuning (label-safe)

- Val window per panel = last ~20% of pretest span:
  june15 val_start=2026-05-25 (May25–31, 7d); oct panels
  val_start=2026-09-25 (Sep25–Oct11, 17d). Val rows = matched train
  rows with bin >= val_start.
- Tune-fit rows = matched train rows with bin_end+15m <= val_start
  (15-min label purge before val block; Apr warmup never trained).
- TUNING PHASE: peer PCA refit on G ∩ pre-val rows only (causal
  freeze before validation); ridge scaler per fit on tune rows.
- Selection: per panel, per variant ({XP+F}, {XP+F+U}) separately,
  argmin equal-name mean val MSE across the 4 combos (same val rows
  and budget for both variants). Common-setting sensitivity also
  reported. Test losses NEVER used for selection.
- FINAL PHASE: peer PCA on full pretest G (= existing peer_fit pkl),
  selected combo refit on ALL matched pretest rows, predict locked
  test rows once.

## Metrics

Equal-name relMSE (%) per panel, paired contiguous UTC-day block
bootstrap over panel test calendar, synchronized draws across all
contrasts, B=2000 seed=7, blocks 1/3/5 (3d primary), per-name + LOO.
Contrasts: T_vs_R (tree vs ridge, no U — head-to-head),
TU_vs_T (tree+U vs tree — PRIMARY), RU_vs_R (U under ridge, ref),
TU_vs_RU (tree+U vs ridge+U). Neg = first model better... convention:
relMSE(m1 vs m0)=100*(MSE_m1/MSE_m0-1), negative = m1 improves.

## Limits

~8 min wall-clock cap, threads<=4; partial results reported if cap
hit (per-name completion logged). Ridge-on-val reference reported.
Retrospective robustness only.
