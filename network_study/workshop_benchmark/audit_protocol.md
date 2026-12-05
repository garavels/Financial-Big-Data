# Workshop benchmark — audit & locked protocol

Date: 2026-12-03. Scope: 17-equity-perp panel, `fwd_rv_15m` target only.
All outputs under `network_study/workshop_benchmark/`. Prior artifacts in
`network_study/` and `data/clean/hyperliquid/` are read-only inputs.

## 1. Audit of the original pipeline

### Target / feature alignment — CLEAN

- `fwd_ret_5m`: log mid-price change over the *next* 5-min bin
  (`features.py:targets`, `p_end` at bin end, shifted one bin forward).
- `fwd_rv_15m`: `sqrt(sum r_i^2)` over 1-min mid log-returns whose
  timestamps lie strictly **after** bin end and within +15 min
  (`searchsorted(..., side="right")`). Volatility scale, not variance.
- Features are contemporaneous or trailing: `x_rv` uses returns inside
  the bin; Z network uses trades in bins `[b-11, b]` (trailing 60 min,
  includes current bin, nothing after). `us_open` is a same-bin flag.
- `analysis_frame` restricts to `ANALYSIS_START..END` by date string;
  `transform` is deterministic log1p+fillna(0) — no fitted parameters.

### Fit-only transformations — CLEAN

- `cluster.py`: `StandardScaler` and `GaussianMixture` are fit on
  `X[tr]` (train indices) only; posteriors on test rows are therefore
  out-of-sample w.r.t. the mixture.
- `predict.py` / `pool.py`: scalers and ridge refit per target on
  train rows only; pooled per-coin standardization uses each coin's
  train rows; pooled GMM/ridge on pooled train.

### Label-overlap purge — MINOR LEAK (fixed here)

- Original `predict.py`/`pool.py` dropped the last **2** train bins
  before the split for `fwd_rv_15m`. A 15-min target spans 3 future
  5-min bins, so the correct purge is **3** bins. The kept bin
  `c-3` has ~5 min (1/3) of its label window inside the test period —
  a small leakage affecting original C-vs-B deltas by a negligible
  amount, but it is a real leak and is corrected in this benchmark
  (uniform purge of 3 bins for every model, identical rows).

### Pooled scaling/weights — CLEAN (with note)

- Per-coin train-only z-scoring then pooled scaler fit on pooled train;
  coin dummies + `us_open` as controls. Weights are uniform per bin;
  coins with more bins dominate pooled metrics only through row count
  (all coins have identical bin counts → effectively equal weight).

### Placebo invariants — VERIFIED BY CONSTRUCTION + spot check

`network_features(placebo=True)` permutes **seller wallet codes within
each trailing 60-min window** (`sc[rng.permutation(len(sc))]`),
leaving buyers, trade notionals, timestamps and window membership
fixed. Consequences:

- **Preserved exactly**: trades/window, notional multiset, buyer-side
  address multiset, seller-side address multiset, `z_nnodes` (same
  address set), time/bin placement, all X and U features (placebo
  parquet reuses the real row and swaps only Z columns).
- **Destroyed**: every edge-dependent statistic — density, eigenvector
  centrality distribution, centrality-weighted OFI, assortativity,
  clustering, components/LCC, edge Jaccard.
- **Approximately, not exactly, preserved**: per-wallet *notional*
  totals — a trade keeps its size and buyer but receives a random
  seller identity, so wallet-level volume pairing is only preserved in
  aggregate, not per wallet.
- **No future information**: permutation uses only the trailing window;
  `rng` seeded once per coin (`seed=0` for all coins in the original
  run — deterministic, single seed → flagged limitation).

Empirical check (`out/placebo_margin_check.csv`): `z_nnodes` identical
real-vs-placebo on 100% of bins for every coin (17/17) — confirms the
invariant; all other Z columns differ as designed.

### Retrospective reuse

The workshop reuses the same chronological 70/30 split dates as the
original study. Those test dates have already been inspected in prior
results → **all scores here are retrospective/model-selection evidence,
not untouched confirmation**. The specification below is locked before
scoring; no additional data will be fetched.

## 2. Locked benchmark protocol

Target: `fwd_rv_15m` (volatility scale; `y_var = y^2` used only for
QLIKE). Rows: analysis-window bins per coin with finite target
(missingness reported). Split: chronological 70/30 per coin; train
purged by **3 bins** at the cutoff (label-overlap); identical row mask
across all models. No normalization or tuning on test; all scalers fit
on train folds only.

Feature sets (nested, identical construction):

| set | contents |
|---|---|
| `XP`  | X cols + HAR: trailing RV over 15 min (3 bins), 1 h (12), 24 h (288) computed causally from `x_rv`; intraday seasonality sin/cos of minute-of-day (UTC); `us_open` retained |
| `XPU` | XP + U cols |
| `XPZ` | XPU + real Z cols |
| `XPZS`| XPU + placebo Z cols (seed 0; seed 1 robustness if generated) |

Models:

- `persist`: prediction = trailing-15-min RV (`har_rv_15m`), no fit.
- `har_lin`: ridge (alpha=1.0, standardized) on `[har_rv_15m,
  har_rv_1h, har_rv_24h, sin, cos, us_open]` only.
- `ridge`: sklearn Ridge alpha=10.0, StandardScaler fit on train.
- `hgb`: HistGradientBoostingRegressor, fixed modest params
  (`max_iter=200, learning_rate=0.05, max_leaf_nodes=31,
  l2_regularization=1.0, early_stopping=False`), no scaling.

Validation: chronological **expanding** CV inside train only (4 folds,
min train 30% of train, 3-bin purge at each cutoff) → reported as
internal diagnostic; final model refit on all purged-train rows →
locked test predictions.

Comparisons (percent MSE differences, `100*(MSE_a-MSE_b)/MSE_b`):

1. `U vs X+`: XPU − XP
2. `Z vs U`:  XPZ − XPU
3. `Z vs scrambled`: XPZ − XPZS

Uncertainty: paired block bootstrap over **common contiguous day-blocks
shared across assets** (same resampled days applied to all coins →
preserves cross-asset dependence), 500 reps, percentile 95% CI.
Robustness: QLIKE on variance scale
`mean(y_var/p_var − log(y_var/p_var) − 1)`, `p_var = max(pred,eps)^2`,
`y_var` clipped at 1e-10 (zero-RV bins exist).

Smoke test NVDA/TSLA/GOOGL → then all 17, same fixed protocol.
