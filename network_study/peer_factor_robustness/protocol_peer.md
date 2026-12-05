# Protocol — peer-factor robustness (FROZEN before scoring)

Date: 2026-12-05. Retrospective sensitivity analysis; local parquet
cache only; no downloads/collector/pushes. Question: does the
wallet-activity (U) gain survive controlling for a peer
volatility factor, and does the peer factor itself help?

## Panels (three, separate — never pooled)

| panel | names | features dir | train rows | test |
|---|---|---|---|---|
| june15 | 15 eligible orig names (SPCX,NBIS excluded by listing) | earlier_period_replication/data | bins >= 2026-05-01, bin_end+15m <= 2026-06-01 (exact purge; Apr 29–30 warmup allowed for lags/HAR only, NOT train rows — fixes bench_early tr_mask) | 2026-06-01..06-30, common dates = frozen common_dates.csv (29) |
| oct17 | original 17 (incl SPCX,NBIS) | repo-root data/clean/hyperliquid | bins >= 2026-07-20, bin_end+15m <= 2026-10-12 | 2026-10-12..11-17, common dates computed coverage-only |
| oct9 | 9 archival new names | archival_new_names/data | same as oct17 | same test window, own common dates |

Oct17 and oct9 share identical test dates → results are NOT
independent; reported separately, dependence disclosed.

## Target / features / model (unchanged recipe)

- Target: `fwd_rv_15m` (15-min forward book-mid RV), 5-min origin
  grid; identical to prior benches.
- XP = X_COLS + har_rv_{15m,1h,24h} + sin/cos_mod (add_har_season,
  usable-day-filtered frame — identical code path).
- U = U_COLS (own-wallet features). Ridge alpha=10, StandardScaler
  fit on train rows only. transform() NaN->0 imputation.
- Purge: train bin_end + 15m <= test start. cov_ok: full 16-min
  book-covered forward window (book_minutes parquet per panel).
- Usable day: fills>0 & books>0 & candles>0 & book-minute coverage
  >=90% (same rule as source panels; orig17 coverage computed fresh).

## Peer factor F (frozen definition)

- Peer RV input `rv15[c,t]` = trailing 15-min realized volatility of
  coin c at bin t = sqrt(x_rv[t-2]^2 + x_rv[t-1]^2 + x_rv[t]^2)
  computed on the FULL feature grid per coin (pre usable-filter),
  merged by bin. Uses only bins <= t (causal; warmup bins allowed).
- Peer set for target n = ALL OTHER names in the same panel
  (june15: 14 peers; oct17: 16; oct9: 8). No substitutions ever.
- Common train rows G_panel = bins that are train-valid for EVERY
  panel name (usable & cov_ok & finite y & finite own rv15) AND have
  finite rv15 for every panel name -> complete peer matrix.
- Per name n: each peer p's rv15 standardized by mean_p/std_p computed
  ON G_panel ONLY (target n excluded from its own peer set before
  standardization and PCA). Z matrix on G_panel -> correlation PCA ->
  PC1 loading vector w_n (sign: sum(w)>0). Frozen forever.
- F_n[t] = sum_p w_np * z_p[t] for every bin t where ALL peers' rv15
  finite (train AND test; same w, same mean/std — no refit, no peer
  substitution at test; asserted in code).
- Sensitivity factor FEW_n[t] = mean_p z_p[t] (equal-weight
  standardized peer RV, same frozen stats).
- Matched rows: all four models XP, XP+U, XP+F, XP+F+U on identical
  train/test rows per name = base masks AND F_n finite.
  Native rows: XP/XP+U on base masks without F requirement
  (reproduces corrected June no-factor benchmark).

## Models per name (6 fits)

XP, XPU=XP+U, XPF=XP+F_pc1, XPFU=XP+F_pc1+U,
XPFew=XP+F_ew, XPFUew=XP+F_ew+U. (XP/XPU saved on both native and
matched row sets; F models matched only.)

## Metrics (per panel, per factor kind pc1/ew)

Equal-name relative MSE, neg = second model worse... convention:
relMSE(m1 vs m0) = 100*(MSE_m1 - MSE_m0)/MSE_m0 per name, equal-weight
mean over names. Contrasts (matched rows, primary):
  A: XPU vs XP        (U vs base)
  B: XPFU vs XPF      (U vs base+F)
  C: XPF vs XP        (F vs base)
  D: B - A            (paired difference in wallet gains, pp)
EW sensitivity: B_ew, C_ew (A identical, F-free).
Native-vs-matched: A_native vs A_matched reported; June A_native
must reproduce +0.320744% (corrected benchmark) — verified, not assumed.

Bootstrap: paired contiguous UTC-day moving blocks over the panel's
full test calendar (missing days stay inside blocks), synchronized
draws across ALL contrasts (same resample indices), B=2000, seed=7;
block lengths 1/3/5, 3-day primary. LOO per contrast. Per-name
effects + counts/dates saved. No post-hoc changes.

## Diagnostics (descriptive only)

Per name: eigenvalues + PC1 share of peer correlation matrix on G;
PC1 loading stability = cosine similarity of loadings refit on first
vs second half of G (sign-aligned). No MP-law/iid claims (overlapping
serial data). Coverage CSV per panel: rows, dates, F-drop counts.

## Limitations (declared up front)

Retrospective; recipe/alpha selected on later period; June fit is
in-sample-period robustness not prospective; Oct panels share test
dates; rv15 on unusable-day bins uses ffill'd ~0 x_rv (documented);
F-validity requirement slightly shrinks matched rows vs native.
