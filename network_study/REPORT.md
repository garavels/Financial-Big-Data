# Network Information in Equity Perpetual Futures — PoC Report

**Question:** Does trader network topology (Z) provide useful information
beyond traditional market microstructure (X) and individual-trader
features (U) on Hyperliquid equity perps?

**Verdict: INCONCLUSIVE** — with an important split:

- **Descriptive usefulness: YES.** Network features carry non-redundant
  information and produce materially different temporal market states.
- **Predictive usefulness of the Z feature family: YES.** Adding Z gives
  a small but highly consistent improvement for 15-minute realized-
  volatility forecasts (14/17 coins individually significant; pooled
  CI excludes zero). Returns remain unpredictable.
- **Attribution to *genuine topology*: NOT CONFIRMED.** The pooled
  placebo shows scrambled networks (same wallet activity/intensity,
  randomized counterparties) reproduce essentially the entire gain —
  i.e. most of the predictive content is activity/size structure encoded
  in network aggregates, not counterparty topology per se. Genuine
  topology effects appear coin-specific (6/17 coins favor real
  topology, 3/17 favor placebo).

---

## 1. Data

Source: `hf://datasets/Hydromancer/hyperliquid-reservoir`
(`fills_perp`, `orderbooks_perps`, `candles_1m`), deployer namespace
`xyz:` — **17 equity perpetual futures**:

- Original: `NVDA`, `TSLA`, `GOOGL`
- Tier 1 (consistent US mega/large-cap tech): `INTC`, `AMD`, `MU`,
  `AAPL`, `MSFT`, `AMZN`, `META`, `HOOD`
- Tier 2 (attention-cycle names): `SNDK`, `SKHX`, `CRCL`, `SPCX`,
  `NBIS`, `CRWV`

Window: **2026-07-20 → 2026-11-17** (121 analysis days + 2 warmup;
123 extraction days, all present, zero errors).

Validation (`validation_summary.md`, DuckDB over ~188M fill rows):
94,011,040 unique trades; every `trade_id` has exactly 2 rows (one buy +
one sell), exactly 1 `crossed` row, price/size identical within pairs,
0% self-trades, 0% duplicate (trade_id,address). Only 3 anomalous
4-row trade_ids (0.000003%). Last-trade-price vs candle-close: median
0, p99 ≤ 5e-4. US cash-hours share of fills = 36.4%; weekend = 12.5%.

## 2. Features (5-min bins)

Per coin: ~34,848 analysis bins (121d × 288), 41 columns.

- **X**: returns, lagged returns, realized vol, volume, trade count,
  signed OFI, spread, book imbalance, `us_open`.
- **U**: active wallets, volume HHI, top-1/top-5 shares, position churn,
  taker/maker HHI, trade-size stats.
- **Z**: weighted counterparty network over trailing 60-min window —
  nodes, density, eigenvector-centrality dist, centrality-weighted OFI,
  assortativity, clustering, components, LCC share, edge Jaccard
  persistence.
- Targets: `fwd_ret_5m`, `fwd_rv_15m`.

## 3. Descriptive results

### 3a. Feature redundancy

OOS ridge of each Z feature on X+U (`cluster_summary.csv`,
`feature_corr_*.png`): mean R² now **0.15–0.34 across all 17 coins**
(vs −2.19…+0.15 in the 30-day run). With 4× data, X+U explains a
meaningful share of Z variance — driven by activity-correlated
components (nnodes, density scale with trading intensity). Genuine
topology statistics (assortativity, clustering, centrality dispersion,
edge persistence) remain in a separate correlation cluster → **Z is
partially but not fully redundant**.

### 3b. Temporal clustering (diagonal GMM, K=2..6 by train BIC)

K* = 6 for nearly every coin/set. ARI(B vs C) = **0.22–0.55** → adding Z
re-assigns 45–78% of bins: a materially different state partition.
State profiles (`state_means_*.csv`, `states_*` PNGs, 136 figures)
show C-states separating along topology dimensions (clustering,
centrality concentration, fragmentation, edge persistence) at similar
volatility/activity levels — economically interpretable subdivisions,
not just activity re-binning.

## 4. Predictive results

Ridge (α=10), chronological 70/30 split, `us_open` control (+ coin
dummies pooled), train-window trimming for RV targets, paired
moving-block bootstrap (1-day blocks) for C−B MSE CIs.

### 4a. Per-coin, direct features — `fwd_rv_15m` OOS R² (C−B)

C beats B on **15/17 coins**; bootstrap CI entirely below zero on
**14/17**:

| coin | B | C | ΔR² | rel. MSE ↓ |
|---|---|---|---|---|
| NVDA | 0.500 | 0.535 | +0.035 | ~6% |
| AMD  | 0.548 | 0.570 | +0.022 | ~5% |
| AMZN | 0.226 | 0.248 | +0.022 | ~3% |
| AAPL | 0.465 | 0.487 | +0.022 | ~4% |
| CRWV | 0.491 | 0.512 | +0.021 | ~4% |
| META | 0.483 | 0.502 | +0.019 | ~4% |
| MSFT | 0.426 | 0.445 | +0.019 | ~3% |
| SNDK | 0.535 | 0.553 | +0.018 | ~4% |
| MU   | 0.568 | 0.580 | +0.012 | ~3% |
| INTC | 0.315 | 0.328 | +0.013 | ~2% |
| NBIS | 0.523 | 0.536 | +0.014 | ~3% |
| TSLA | 0.538 | 0.549 | +0.011 | ~3% |
| CRCL | 0.529 | 0.538 | +0.009 | ns |
| HOOD | 0.473 | 0.479 | +0.006 | ~1% |
| SPCX | 0.513 | 0.520 | +0.006 | ~1% |
| GOOGL| 0.330 | 0.330 | −0.000 | ns |
| SKHX | 0.526 | 0.520 | −0.006 | ns (worse) |

`fwd_ret_5m`: R² ≈ 0 or negative for every set/coin — **no return
predictability** at 5-min horizon on 4× data either.

Posterior-state ridge remains worse than direct features throughout
(e.g. pooled rv: C-post 0.393 vs C-direct 0.500) — GMM compression
loses information.

### 4b. Pooled cross-coin run (592,416 rows; per-coin train-only
standardization → pooled GMM + ridge, coin dummies)

| target | approach | A | B | C | ΔMSE CI (C−B) |
|---|---|---|---|---|---|
| rv_15m | direct    | 0.480 | 0.488 | **0.500** | **[−2.0e-7, −0.7e-7]** ✓ |
| rv_15m | posterior | 0.432 | 0.406 | 0.393 | ∋ 0 (C worse) |
| ret_5m | both      | ≈0    | ≈0    | ≈0    | ∋ 0 |

Pooled C-vs-B: **−2.4% MSE, 95% CI excludes zero** — the incremental
value is real and consistent across coins.

### 4c. Placebo test (counterparty-scrambled networks)

Per-coin real-vs-placebo C comparison (`placebo_compare.csv`),
rv direct: real topology significantly better on **6/17** coins
(INTC, MU, MSFT, META, SNDK, SKHX), placebo significantly better on
**3/17** (HOOD, SPCX, NBIS), rest ns.

Pooled placebo run: scrambled-Z C reaches R² = 0.500 vs real-Z 0.500 —
**the pooled gain is fully reproduced by networks with randomized
counterparties**. I.e. the predictive content sits in activity/size
structure that survives scrambling (degree/activity distributions,
window sizes), not in who-trades-with-whom.

## 5. Verdict

**INCONCLUSIVE** — precisely:

- The Z *feature family* adds useful information: descriptive
  non-redundancy + a small, consistent, statistically significant
  volatility-forecasting gain (the experiment's YES criteria for
  "network information" broadly interpreted).
- But the placebo indicates this gain is **mostly not genuine
  counterparty topology** — it is activity-correlated network
  aggregates. True topology effects are coin-specific and inconsistent
  (6/17 vs 3/17).
- Returns: nothing, on any specification.

If the question is read strictly as "does *counterparty topology per se*
add predictive value beyond X+U" → the pooled evidence says **no
material topology-specific improvement** (scrambled networks suffice),
with a minority of coins showing genuine-topology effects. If read
loosely as "do network-derived features help" → **yes, for volatility**.

## 6. Limitations

- Placebo preserves wallet marginals but destroys all pairing
  structure; it cannot distinguish "topology matters" from "any
  consistent counterparty pairing matters", and per-coin placebo tests
  are underpowered (multiple-comparison noise: 34 CIs → expect ~2 false
  positives each direction).
- Z features are partly mechanical functions of activity (nnodes,
  density ~ U features); the placebo gain likely reflects this
  overlap.
- Linear ridge + diagonal GMM only; nonlinear topology×state
  interactions unexplored.
- Weekend/overnight microstructure differs structurally (12.5% of fills
  on weekends); `us_open` is a coarse control.
- Some underlyings are exotic (SPCX=SpaceX, SKHX/SKHY=SK Hynix,
  CRWV/NBIS=AI infra, CRCL=crypto-adjacent) — results may not
  generalize to plain large-cap equities.
- Candle gaps exist for thinner coins (CRWV max 172-min gap) → some
  target bins are stale-price RV.

## Reproduce

```
cd network_study
./run_all.sh   # extract -> validate -> features(3 shards) ->
               # cluster -> predict -> pool
```

Scripts: `config.py`, `extract.py`, `validate.py` (DuckDB),
`features.py` (shardable), `analysis_common.py`, `cluster.py`,
`predict.py`, `pool.py`.
Data: `data/clean/hyperliquid/` (4.5GB, 123 days × 17 coins).
Figures + CSVs: `figures/network_study/`.
