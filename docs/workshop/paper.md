---
title: "Do Trader Networks Help Forecast Equity-Perpetual Volatility? Evidence from Hyperliquid"
date: "December 2026"
documentclass: article
classoption: [twocolumn]
numbersections: true
---

## Abstract

Perpetual futures on individual stocks ("equity perps") record every
trade with the wallet identifiers of both sides, so unlike ordinary
market data they reveal not only how much trading happened but also
who traded with whom. We ask whether this extra information improves
short-horizon forecasts on 17 equity perps traded on Hyperliquid
(July--November 2026, about 187 million fill records). Adding
wallet-activity features to standard market features reduces
15-minute volatility forecast error by roughly 1% (ridge regression,
12 October--17 November; replicated on nine names unused in
development on the same dates). Adding counterparty-network features
on top gives no reliable further gain, and networks with scrambled
counterparties reproduce most of the effect: the useful signal is
trading activity, not who-trades-with-whom. Five-minute returns remain
unpredictable in every specification tested. The volatility gain did
not clearly replicate in an earlier June test, shrank after
controlling for peer volatility, did not help boosted trees, and did
not transfer to cash stocks.

## 1. What equity perps let us observe

A perpetual future (a "perp") is a derivative contract that tracks
the price of an underlying asset with no expiry date. On Hyperliquid,
traders can hold perps on individual companies such as NVDA and TSLA.
Two features of this market matter for our study.

First, every executed trade is recorded with the wallet addresses of
both counterparties: the buyer and the seller. A wallet is a
pseudonymous identifier, but it is consistent over time. We can
therefore reconstruct each trader's activity and the pattern of who
trades with whom, not just prices and volumes.

Second, trading does not stop when the US stock market closes. In our
sample only 36.4% of fills occur during regular US cash hours
(9:30--16:00 ET on weekdays), and 12.5% occur on weekends. The data
covers overnight and weekend price formation that cash-market datasets
miss.

We do not isolate an "overnight effect" in this paper. We include a
simple flag for whether the US market is open as a control variable,
and we compute all features continuously over the full day.

The scale is large: 17 equity perps, 123 calendar days
(18 July--17 November 2026), about 187 million fill records in the
analysis window, corresponding to roughly 94 million unique trades.
Each coin is aggregated into 5-minute bins, giving about 34,848 bins
per coin.

## 2. The experiment: adding information step by step

The forecasting task is simple to state. At the end of each 5-minute
interval, predict two things using only information available at that
moment: the coin's return over the next 5 minutes, and its
volatility -- the typical size of price moves -- over the next 15
minutes. Volatility is what risk managers and options traders care
about; returns are what most return-prediction papers chase.

We compare three nested sets of inputs.

- **Market data (X).** The coin's own recent returns, realized
  volatility, volume, trade count, order-flow imbalance (whether buys
  or sells dominate), bid-ask spread, order-book imbalance, and the
  US-market-open flag.
- **Wallet activity (U).** Aggregates over the wallets that traded in
  the interval: how many distinct wallets were active, how
  concentrated their volume is, how much positions changed hands,
  maker/taker concentration, and trade-size statistics.
- **Trading network (Z).** The shape of the "who-traded-with-whom"
  graph built from the trailing 60 minutes: how many wallets appear,
  how densely they are connected, whether a few wallets dominate,
  how clustered the graph is, and how stable its links are from one
  window to the next.

One concrete example makes the comparison tangible. Focus on NVDA in
the locked test window (12 October--17 November 2026), predicting
15-minute volatility with ridge regression. Market features plus
trailing-volatility averages give a test MSE of $2.95\times10^{-6}$.
Adding wallet-activity features lowers it to $2.91\times10^{-6}$
(about $-1.2\%$). Adding network-topology features on top gives
$2.92\times10^{-6}$ -- slightly worse. The wallet activity helped;
the network shape did not.

A placebo test sharpens the question. For each window we randomly
re-assign seller identities while keeping every trade's size, time,
and buyer fixed. This preserves how much trading each side does but
destroys which buyer faced which seller. If scrambled networks
forecast as well as real ones, the predictive content is
activity-and-size structure, not genuine counterparty topology.

## 3. Do these features improve forecasts?

Two targets give two different answers.

**Five-minute returns: no.** Out-of-sample $R^2$ is approximately
zero or negative for every coin, every feature set, and both model
families, in the original study and in the audited benchmark. We find
no reliable return predictability at this horizon.

**Fifteen-minute volatility: a modest, fairly consistent
improvement -- but the decomposition matters.** The original study
compared market+wallet features against market+wallet+network
features and found a pooled MSE reduction of about 2.4% (confidence
interval excludes zero; 15 of 17 coins improved, 14 of 17 with
intervals excluding zero). The stricter audited benchmark decomposed
this gain on the same test window:

- Wallet activity vs market-only: $-1.09\%$ MSE, 95% CI
  $[-1.34, -0.79]$, with 16 of 17 names improving.
- Network vs wallet activity: $-0.06\%$, CI $[-0.30, +0.24]$ --
  nothing.
- Real vs scrambled networks: $-0.17\%$, CI $[-0.32, -0.07]$ -- a
  tiny pooled edge concentrated in a few names and based on a single
  scramble seed.

So the improvement is linked to wallet activity: how much trading
happens and how concentrated it is. The actual network -- who traded
with whom -- did not clearly add value beyond it. Genuine topology
effects appear coin-specific (6 of 17 coins favor real topology, 3 of
17 favor the placebo in the original per-coin test).

Table~\ref{tab:main} collects the key comparisons. All effects are
percent changes in out-of-sample MSE of the 15-minute volatility
forecast; negative means the added information helps.

: Key comparisons. Effect = percent change in test MSE (negative =
added information helps). Intervals are 95% paired block-bootstrap
confidence intervals. {#tab:main}

| Study window | Names | Comparison | Effect | 95% CI |
|---|---|---|---|---|
| Oct 12--Nov 17 | 17 | Wallet activity vs market only (ridge) | $-1.09\%$ | $[-1.34, -0.79]$ |
| Oct 12--Nov 17 | 17 | Network vs wallet activity | $-0.06\%$ | $[-0.30, +0.24]$ |
| Oct 12--Nov 17 | 17 | Real vs scrambled network | $-0.17\%$ | $[-0.32, -0.07]$ |
| Oct 12--Nov 17 | 9 new | Wallet activity vs market only | $-1.47\%$ | $[-1.63, -1.24]$ |
| Jun 1--30 | 15 | Wallet activity vs market only | $+0.32\%$ | $[-0.59, +1.47]$ |
| Oct 12--Nov 17 | 17 | Wallet gain after peer-vol control | $-0.91\%$ | $[-1.03, -0.73]$ |
| Oct 12--Nov 17 | 9 | Wallet gain shrink from peer control | $+0.42$ pp | $[+0.27, +0.53]$ |
| May--Jun, Oct | 15/17/9 | Wallet features in boosted trees | $\approx 0$ | all incl. 0 |
| Jul 20--Oct 23 | 3 | Perp features $\to$ cash-stock vol | $+4.43\%$ | $[+0.85, +8.21]$ |
| Oct 12--Nov 17 | 17 | Any features $\to$ 5-min returns | $\approx 0$ $R^2$ | -- |

## 4. Where does the volatility result hold?

We probe the October result along five directions.

**(a) Same-date nine-name holdout: cross-name generalization.** Nine
perps never used in development -- SMSN, MSTR, MRVL, MRNA, CBRS,
KIOXIA, COIN, LITE, RKLB -- were tested on the *same*
12 October--17 November window. The equal-name MSE change is
$-1.47\%$ (CI $[-1.63, -1.24]$); all nine names improve, and
dropping any single name keeps the estimate between $-1.03\%$ and
$-1.60\%$. The recipe generalizes across names on this calendar
period. Because the dates overlap the original test window, this is
not a cross-time replication.

**(b) Earlier June test: cross-time check.** Models trained only on
May data were tested on 1--30 June across 15 eligible original names.
The equal-name estimate is $+0.32\%$ with CI $[-0.59, +1.47]$ -- the
interval includes zero, so the gain does not clearly replicate. The
pooled sign is driven by one name, SKHX ($+18.8\%$ worse with wallet
features); dropping it yields about $-1\%$, and 14 of 15 names
individually improve.

**(c) Horizon checks.** On the nine holdout names, the wallet-activity
gain holds at every horizon tested: $-1.49\%$, $-1.47\%$,
$-1.16\%$, and $-0.96\%$ for 5, 15, 30, and 60-minute volatility
forecasts, all with intervals excluding zero. The effect is largest
at short horizons and decays as the target becomes more persistent.

**(d) Peer-volatility control.** We built a "peer factor": the first
principal component of the other panel names' trailing 15-minute
volatility. This common equity-perp volatility factor is itself a
strong predictor ($-1.4\%$ to $-2.1\%$ MSE on the October panels,
$-1.4\%$ even in June). Controlling for it shrinks the wallet
activity's gain by $+0.14$ percentage points on 17 names and
$+0.42$ pp on 9 names -- both intervals exclude zero, so part of the
wallet signal overlaps common volatility. But wallet activity remains
independently helpful: $-0.91\%$ and $-1.02\%$ MSE, intervals
excluding zero. June stays null.

**(e) Boosted trees.** Small tuned gradient-boosted trees beat ridge
on features without wallet activity ($-24.7\%$ in June, CI excludes
zero; $-4.1\%$ and $-5.3\%$ on the October panels, wide intervals).
Adding wallet features to the tree does not help anywhere
($+0.67\%$, $-0.58\%$, $+0.07\%$; all intervals include zero): the
tree already extracts the activity information nonlinearly. The
wallet gain is specific to the linear model.

**(f) Cash-stock pilot.** Can perp information improve forecasts of
the underlying cash stock's next-15-minute variance? On NVDA, TSLA,
and GOOGL (69 sessions, 20 July--23 October), adding perp market and
wallet features made cash-volatility forecasts *worse*: $+4.43\%$
MSE, CI $[+0.85, +8.21]$, driven by GOOGL ($+11.9\%$ per-name); NVDA
and TSLA were near null. Perp and cash volatilities correlate
strongly at the same moment (0.68--0.86) yet the perp features did
not transfer out-of-sample.

Other null results worth reporting alongside the positives: the
variance-scale QLIKE metric is unstable because near-zero predictions
dominate; network-augmented market-state clustering re-assigns 45--78%
of bins but forecasts worse than direct features; a naive persistence
forecast is 33% worse and a HAR-linear baseline 4.6% worse than the
full ridge.

## 5. What we can conclude

Each claim below is tied to a specific model, target, asset set, and
date range.

1. **Wallet-activity features improve 15-minute volatility
   forecasts.** Ridge regression on 17 Hyperliquid equity perps,
   12 October--17 November 2026: $-1.09\%$ MSE versus market-only
   features, interval excluding zero, 16 of 17 names improving.
   Replicated cross-name on nine unused names over the same dates
   ($-1.47\%$), and across 5--60 minute horizons.
2. **They do not improve 5-minute return forecasts.** No tested
   specification on any coin produced reliable return predictability.
3. **Counterparty topology adds no reliable value beyond wallet
   activity.** Network-vs-activity is $-0.06\%$ (interval includes
   zero); real-vs-scrambled is $-0.17\%$, concentrated in a few
   names and a single scramble seed.
4. **The October gain is conditional.** It shrank by roughly 13--29%
   after controlling for peer volatility but remained significant; it
   did not clearly replicate in the earlier June test; it did not
   help boosted trees; and it did not transfer to cash stocks.

We do not claim causality, we did not remove all common correlation,
we do not beat the state of the art, and we demonstrate no profitable
strategy. All test windows were previously inspected during model
development, so every result here is retrospective evidence, not
prospective validation. A prospective replication requires at least
45--90 days of new data collection and is specified but not yet run.

## Sources and artifact index

The verified research archive consists of frozen protocols, result
memos, and result CSVs under `network_study/`. Dataset: Hydromancer
`hyperliquid-reservoir` on Hugging Face (CC-BY-4.0), a static
snapshot ending 2026-11-17; fills, order-book, and 1-minute candle
parquet files. Protocols were frozen before scoring in each study.

| Study | Protocol | Result memo | Key outputs |
|---|---|---|---|
| Original panel | -- | `network_study/REPORT.md` | `figures/network_study/` |
| Data validation | -- | `network_study/validation_summary.md` | DuckDB audit |
| Audited benchmark | `network_study/workshop_benchmark/audit_protocol.md` | `network_study/workshop_benchmark/memo.md` | `workshop_benchmark/out/` |
| Nine-name holdout | `archival_new_names/protocol.md` | `archival_new_names/memo.md` | `archival_new_names/out/` |
| Horizon checks | `archival_new_names/horizon_robustness/freeze.md` | `horizon_robustness/memo.md` | `horizon_robustness/*.csv` |
| June replication | `earlier_period_replication/protocol.md` | `earlier_period_replication/memo.md` | `earlier_period_replication/out_early/` |
| Peer-vol control | `peer_factor_robustness/protocol_peer.md` | `peer_factor_robustness/memo_peer.md` | `peer_factor_robustness/out/` |
| Boosted trees | `boosted_wallet_benchmark/protocol_tree.md` | `boosted_wallet_benchmark/memo_tree.md` | `boosted_wallet_benchmark/out/` |
| Cash pilot | `cross_market_pilot/protocol.md` | `cross_market_pilot/memo.md` | `cross_market_pilot/out/` |
| Prospective plan | `fresh_perp_replication/protocol.md` | `fresh_perp_replication/feasibility_report.md` | collector spec only |

All paths are relative to the repository root. Result memos contain
the per-name tables reproduced in Appendix~G.

\appendix

# Appendices

## A. Data sources and coverage

**Perp panel (original 17 names).** Source: Hugging Face dataset
`Hydromancer/hyperliquid-reservoir` (CC-BY-4.0), configs
`fills_perp`, `orderbooks_perps`, `candles_1m`, deployer namespace
`xyz:`. The snapshot is static and ends 2026-11-17. Extraction covers
2026-07-18 to 2026-11-17 (123 day-files per source, all present);
the analysis window is 2026-07-20 to 2026-11-17 (121 days plus 2
warmup days). Coins: NVDA, TSLA, GOOGL (original three); INTC, AMD,
MU, AAPL, MSFT, AMZN, META, HOOD (tier 1); SNDK, SKHX, CRCL, SPCX,
NBIS, CRWV (tier 2).

Validation (`network_study/validation_summary.md`, DuckDB over
~188M fill rows): 94,011,040 unique trades; every `trade_id` has
exactly 2 rows (one buy, one sell), exactly 1 `crossed` row;
price/size identical within pairs; 0% self-trades; 0% duplicate
(trade_id, address); only 3 anomalous 4-row trade_ids
(0.000003%). Last-trade price vs candle close: median 0, p99
$\le 5\times10^{-4}$. US cash-hours share of fills: 36.4%; weekend
share: 12.5% (23,417,488 rows). Some thin coins have candle gaps
(max 172-minute gap for CRWV), so a small number of target bins use
stale prices.

**Nine-name holdout.** Same snapshot and window; nine names fixed
before scoring (SMSN, MSTR, MRVL, MRNA, CBRS, KIOXIA, COIN, LITE,
RKLB), all eligible with 37/37 usable test days. MRNA usable from
2026-08-19 (listing). One corrupt book row (MRNA 2026-08-19 13:42)
was dropped; it is the sole invalid quote row across all names and
days.

**June replication.** Same reservoir, earlier files: fills
2026-04-29..06-30 (63/63), books and candles through 2026-07-01
(63/64 and 64/64; only `books_2026-06-18.parquet` missing after
retries). Eligible names: 15 of 17; SPCX and NBIS excluded by listing
dates (coverage rules, not outcomes). Common test dates: 29 (all
June days except 2026-06-18).

**Cash pilot.** Cash 1-minute bars from
`syncster-data/historical-market-data` (public); perp features from
the cached original panel restricted to 14:35--19:45 UTC origins on
US regular sessions. 69 sessions, 2026-07-20..2026-10-23; 63
origins/day; TSLA loses one incomplete session.

**Prospective replication (not run).** The reservoir ends
2026-11-17; Hyperliquid's native API retains only ~5000 1-minute
bars, leaving an unrecoverable 1m-candle gap 2026-11-18..~11-30. A
WebSocket collector (`hlcol`) was built and smoke-validated on
2026-12-03 (WS `trades` and `l2Book` channels verified live; n/volume
match candles exactly on covered minutes), but no post-window data
has been scored. Power analysis on the old test window indicates
45--90 days of accrual are needed for the topology-vs-activity
contrast; recommendation: $\ge 60$ trading days.

## B. Feature construction

All features for bin $t$ use only information up to the end of bin
$t$ (5-minute bins on a UTC grid). Fills are paired into trades
(buyer address, seller address, notional, taker side, timestamp).
Transform: `log1p` on positive-skewed count/volume columns, NaN
filled with 0.

**X -- market data (10 columns):** `x_ret` (log mid-price change in
bin), `x_ret_lag1`, `x_rv` (realized vol of 1-min mid log-returns
inside bin), `x_rv_lag1`, `x_vol` (traded notional), `x_ntrades`,
`x_ofi` (signed order-flow imbalance, notional-weighted),
`x_spread` (mean relative bid-ask spread), `x_bookimb` (mean top-5
book imbalance), `us_open` (weekday 9:30--16:00 ET flag).

**U -- wallet activity (11 columns):** `u_nwallets` (distinct wallet
addresses active in bin, both sides of fills), `u_volhhi` (volume
Herfindahl index), `u_top1`/`u_top5` (top wallet volume shares),
`u_walletcv` (coefficient of variation of per-wallet volumes),
`u_poschurn` (absolute signed flow / total volume), `u_takerhhi`,
`u_makerhhi`, `u_ntakers`, `u_tradeszmean`, `u_tradeszcv`.

**Z -- trading network (11 columns):** built per coin over the
trailing 60 minutes (12 bins). Nodes are wallet addresses; edges are
trades weighted by notional (self-trades excluded from edge
statistics but included in node signed flow). Statistics:
`z_nnodes`, `z_density` ($2E/[n(n-1)]$), `z_evec_mean`,
`z_evec_std`, `z_evec_top1` (eigenvector-centrality distribution via
power iteration with 5% teleportation), `z_cwof`
(centrality-weighted order flow), `z_assort` (weighted degree
assortativity), `z_clust` (mean unweighted clustering coefficient),
`z_ncomp`, `z_lccshare` (number of components, largest-component
share), `z_edgejacc` (Jaccard overlap of edge sets vs previous
non-empty window).

**Targets:** `fwd_ret_5m` = log mid-price change over the next 5
minutes; `fwd_rv_15m` = square root of summed squared 1-minute
book-mid log-returns over the 15 minutes after bin end (volatility
scale). Horizon variants `fwd_rv_H` for H in {5, 15, 30, 60} use the
same construction; H=15 regenerates the stored column exactly
(max|diff| = 0).

## C. Market-state clustering (descriptive)

Per coin and feature set, a diagonal Gaussian mixture model
(GMM) with K = 2..6 components is fit on train rows only (K chosen
by train BIC; K* = 6 for nearly every coin/set). Adding Z re-assigns
a materially different partition: adjusted Rand index between the
X+U and X+U+Z partitions is 0.216--0.552 across coins, i.e. 45--78%
of bins change state. Out-of-sample ridge of each Z feature on X+U
gives mean $R^2$ of 0.147--0.339 across coins -- network features are
partially but not fully redundant with market+activity features.
However, using GMM posterior state probabilities as regressors
forecasts worse than direct features throughout (pooled
`fwd_rv_15m`: posterior C = 0.393 vs direct C = 0.500 $R^2$): state
compression loses information. Full state profiles:
`figures/network_study/state_means_*.csv`, `states_*.png` (136
figures).

## D. Placebo construction

For each coin, `network_features(placebo=True)` permutes seller
wallet codes within each trailing 60-minute window
(`sc[rng.permutation(len(sc))]`, seed 0 for all coins), leaving
buyers, trade notionals, timestamps, and window membership fixed.

- Preserved exactly: trades/window, notional multiset, buyer- and
  seller-side address multisets, `z_nnodes`, time/bin placement, all
  X and U columns (placebo parquet reuses the real row and swaps only
  Z columns). Verified empirically: `z_nnodes` identical real-vs-
  placebo on 100% of bins for 17/17 coins; all other Z columns
  differ (`workshop_benchmark/out/placebo_margin_check.csv`).
- Destroyed: every edge-dependent statistic (density, eigenvector
  centrality, centrality-weighted OFI, assortativity, clustering,
  components/LCC, edge Jaccard).
- Approximately preserved: per-wallet notional totals (a trade keeps
  size and buyer but gets a random seller; wallet-level volume
  pairing survives only in aggregate).
- No future information: permutation uses only the trailing window;
  deterministic seeded RNG. Limitation: single seed (seed 0);
  additional seeds were not generated.

## E. Peer volatility factor

`rv15[c,t]` = trailing 15-minute realized volatility of coin c at bin
t = sqrt of the sum of squared `x_rv` over the last 3 bins, computed
causally on the full grid. For target name n, the peer set is all
other names in the same panel. Each peer's `rv15` is standardized by
mean/std computed on the common train rows G only (target excluded
before standardization and PCA). The peer correlation matrix on G
yields PC1 via PCA; the loading vector is sign-aligned (sum of
loadings > 0) and frozen. F_n[t] applies the frozen weights to every
bin where all peers' `rv15` is finite -- same weights and stats at
train and test, no peer substitution. An equal-weight variant
(`FEW`) replaces PC1 weights with uniform weights.

Diagnostics (descriptive only): PC1 eigen-share 0.62--0.73 across
panels/names; loading stability (split-half cosine) 0.98--0.999.
G sizes: june15 = 8,922 rows; oct17 = 24,186; oct9 = 15,357 (MRNA's
August listing caps G and restricts matched train rows to ~15.4k for
the other 8 names -- F requires all peers finite; disclosed).

## F. Models, splits, tuning, and inference

- **Ridge regression** (sklearn `Ridge`, alpha = 10.0) with
  `StandardScaler` fit on train rows only; per-name fits in the
  panel studies, pooled fit with coin dummies + `us_open` in the
  original pooled run. HAR-linear baseline: ridge alpha = 1 on
  [har_rv_15m, har_rv_1h, har_rv_24h, sin, cos, us_open] only.
- **HistGradientBoostingRegressor**: workshop fixed params
  (max_iter=200, lr=0.05, max_leaf_nodes=31, l2=1.0,
  early_stopping=False); boosted-tree study tunes a frozen 2x2 grid
  (max_leaf_nodes {7,15} x min_samples_leaf {50,150}, lr=0.05,
  iter=100) on a validation block (last ~20% of pretest; label purge
  before val), selection by equal-name validation MSE, test never
  used for selection.
- **HAR controls**: trailing realized vol over 15 min (3 bins), 1 h
  (12), 24 h (288) computed causally from `x_rv`; intraday sin/cos
  harmonics; computed on the usable-day-filtered frame so gaps cannot
  inject zero-volatility.
- **Splits**: original study chronological 70/30 per coin; workshop
  locked test = last 30% (first test bin 2026-10-12 16:45 UTC, last
  2026-11-17 23:55; 10,455 bins/asset, 37 calendar dates, 177,735
  pooled rows). Panel studies use per-name train/test masks with
  identical rows across compared models.
- **Label-overlap purge**: train bins whose 15-minute label window
  intersects the test start are dropped -- 3 bins at the cutoff
  (audit found the original study dropped only 2; effect negligible,
  corrected in the workshop benchmark).
- **Coverage masks**: a bin is scored only if all 16 minutes of its
  forward window have book coverage; non-usable days (missing fills,
  books, or candles) are dropped before HAR computation.
- **Primary metric**: equal-name relative MSE,
  $100\cdot(\mathrm{MSE}_{a}-\mathrm{MSE}_{b})/\mathrm{MSE}_{b}$
  per name, averaged with equal weight across names (negative = first
  model better). Workshop pooled metric uses pooled rows.
- **Uncertainty**: paired moving-block bootstrap over contiguous
  UTC-day blocks shared across assets (same resampled days for all
  names, preserving cross-asset dependence); 500 reps (workshop,
  seed 7) or 2000 reps (peer/tree studies, seed 7); block lengths
  1/3/5 days with 3-day primary; percentile 95% CIs. June bootstrap
  calendar covers every June day including the missing-book day.
- **QLIKE** (variance scale,
  $\mathrm{mean}(y_v/p_v - \log(y_v/p_v) - 1)$, predictions clipped)
  is reported as a directional check only: near-zero predictions on
  spike bins produce values ~$10^3$--$10^7$ and unstable rankings.
- **Internal validation**: chronological expanding CV inside train
  (4 folds, min train 30%, purge at each cutoff) reported as
  diagnostic only; final models refit on all purged-train rows.
- **Retrospective caveat**: all test dates were inspected during
  development; no untouched-data confirmation exists anywhere in
  this archive.

## G. Full result tables

### G.1 Original study, per-coin `fwd_rv_15m` direct ridge

Out-of-sample $R^2$; C = X+U+Z vs B = X+U. From
`network_study/REPORT.md` section 4a and `figures/network_study/`.

| Coin | B | C | $\Delta R^2$ | Coin | B | C | $\Delta R^2$ |
|---|---|---|---|---|---|---|---|
| NVDA | 0.500 | 0.535 | +0.035 | MSFT | 0.426 | 0.445 | +0.019 |
| AMD | 0.548 | 0.570 | +0.022 | SNDK | 0.535 | 0.553 | +0.018 |
| AMZN | 0.226 | 0.248 | +0.022 | MU | 0.568 | 0.580 | +0.012 |
| AAPL | 0.465 | 0.487 | +0.022 | INTC | 0.315 | 0.328 | +0.013 |
| CRWV | 0.491 | 0.512 | +0.021 | NBIS | 0.523 | 0.536 | +0.014 |
| META | 0.483 | 0.502 | +0.019 | TSLA | 0.538 | 0.549 | +0.011 |
| CRCL | 0.529 | 0.538 | +0.009 | HOOD | 0.473 | 0.479 | +0.006 |
| SPCX | 0.513 | 0.520 | +0.006 | GOOGL | 0.330 | 0.330 | -0.000 |
| SKHX | 0.526 | 0.520 | -0.006 | | | | |

C beats B on 15/17 coins; bootstrap CI entirely below zero on 14/17.
Pooled direct R²: A = 0.480, B = 0.488, C = 0.500; pooled C-vs-B MSE
$-2.4\%$, 95% CI $[-2.0\times10^{-7}, -0.7\times10^{-7}]$ excludes
zero. `fwd_ret_5m`: R² ~ 0 or negative everywhere.

### G.2 Nine-name holdout, per-name relative MSE (XPU vs XP)

Test 2026-10-12..11-17, 10,652 bins/name, ridge alpha=10.
`archival_new_names/out/per_name_holdout.csv`; equal-name pooled
$-1.470\%$ (3-day CI $[-1.630, -1.242]$).

| Name | rel MSE % | Name | rel MSE % |
|---|---|---|---|
| KIOXIA | -5.02 | LITE | -1.05 |
| MRVL | -1.48 | COIN | -0.95 |
| CBRS | -1.42 | MSTR | -0.88 |
| SMSN | -1.34 | RKLB | -0.66 |
| MRNA | -0.43 | | |

LOO range: -1.03% (drop KIOXIA) to -1.60% (drop MRNA).

### G.3 June replication, per-name relative MSE (XPU vs XP)

Test 2026-06-01..06-30, 8,348 bins/name, 29 common days, 15 names.
`earlier_period_replication/out_early/per_name_early.csv`; equal-name
pooled +0.326% (3-day CI [-0.771, +1.442]); corrected peer-study
estimate +0.321% (CI [-0.587, +1.466]).

| Name | rel MSE % | Name | rel MSE % |
|---|---|---|---|
| SNDK | -3.29 | CRWV | -0.23 |
| INTC | -3.01 | META | -0.01 |
| MU | -2.47 | TSLA | -0.25 |
| MSFT | -1.17 | AMZN | -0.28 |
| GOOGL | -0.91 | NVDA | -0.35 |
| AMD | -0.58 | AAPL | -0.41 |
| HOOD | -0.49 | CRCL | -0.43 |
| SKHX | +18.76 | | |

LOO: dropping SKHX gives -0.99%; every other drop stays in
[+0.35, +0.58].

### G.4 Peer-factor contrasts (equal-name rel MSE %, 3-day CI)

`peer_factor_robustness/out/metrics_peer_*.csv`.

| Panel | Contrast | Point | 95% CI |
|---|---|---|---|
| june15 (15 names, 29d) | A: U vs base | +0.321 | [-0.59, +1.47] |
| | B: U vs base+F | +0.157 | [-0.70, +1.13] |
| | C: F vs base | -1.411 | [-2.10, -0.65] |
| | D: B-A (pp) | -0.164 | [-0.40, +0.01] |
| oct17 (17 names, 37d) | A: U vs base | -1.049 | [-1.21, -0.82] |
| | B: U vs base+F | -0.912 | [-1.03, -0.73] |
| | C: F vs base | -1.589 | [-3.22, -0.31] |
| | D: B-A (pp) | +0.137 | [+0.03, +0.24] |
| oct9 (9 names, 37d) | A: U vs base (matched) | -1.438 | [-1.59, -1.18] |
| | A: U vs base (native) | -1.470 | [-1.64, -1.24] |
| | B: U vs base+F | -1.018 | [-1.12, -0.85] |
| | C: F vs base (PC1) | -1.616 | [-2.54, -0.68] |
| | C: F vs base (EW) | -2.076 | [-2.94, -1.23] |
| | D: B-A (pp) | +0.420 | [+0.27, +0.53] |

Negative = first-named model better. oct17 and oct9 share identical
test dates; results are not independent. Per-name extremes: oct9
KIOXIA C = -12.2%; oct17 SKHX C = -4.2%; june15 SKHX B = +14.6%.

### G.5 Boosted-tree contrasts (equal-name rel MSE %, 3-day CI)

`boosted_wallet_benchmark/out/metrics_tree_*.csv`. Matched peer-study
rows; tree = tuned HGB on XP+peer-PC1, with/without U; ridge alpha=10
reference.

| Panel | Contrast | Point | 95% CI |
|---|---|---|---|
| june15 | T vs R (tree vs ridge) | -24.74 | [-29.74, -19.33] |
| | TU vs T (U in tree) | +0.67 | [-0.20, +1.60] |
| | RU vs R (U in ridge) | +0.16 | [-0.70, +1.13] |
| oct17 | T vs R | -4.07 | [-16.75, +8.90] |
| | TU vs T | -0.58 | [-1.47, +0.32] |
| | RU vs R | -0.91 | [-1.03, -0.73] |
| oct9 | T vs R | -5.35 | [-16.05, +5.75] |
| | TU vs T | +0.07 | [-0.88, +1.14] |
| | RU vs R | -1.02 | [-1.12, -0.85] |

Selected tree configs: june15 and oct17 T=(15,50), TU=(15,50); oct9
T=(15,50), TU=(7,50) (leaf nodes, min samples leaf). Ridge validation
MSE is ~2--5x tree validation MSE on all panels.

### G.6 Horizon robustness (nine names, XPU vs XP)

`archival_new_names/horizon_robustness/summary_horizons.csv`; native
samples, equal-name rel MSE %, 3-day CI.

| H | rel MSE % | 95% CI | test bins/name |
|---|---|---|---|
| 5m | -1.490 | [-1.623, -1.256] | 10,654 |
| 15m | -1.470 | [-1.607, -1.246] | 10,652 |
| 30m | -1.161 | [-1.293, -0.922] | 10,649 |
| 60m | -0.956 | [-1.174, -0.675] | 10,643 |

Matched-origin sample agrees (-1.494/-1.472/-1.162/-0.956). Every
name x horizon cell is negative. Secondary cross-horizon diffs
(pointwise, unadjusted): H30-H15 = +0.31 [+0.19, +0.43]; H60-H15 =
+0.50 [+0.27, +0.72].

### G.7 Cash-stock pilot

`cross_market_pilot/out/primary_results.csv`. Cash next-15-min
realized variance at 5-min origins, US regular sessions; 12,978 rows,
69 sessions, 3 names; ridge family selected on validation.

| Contrast | rel MSE | 95% CI (1-day blocks) |
|---|---|---|
| C vs B (perp wallet activity added) | +4.43% | [+0.85, +8.21] |
| B vs A (perp market features added) | +8.17% | [+3.65, +15.32] |
| C vs A | +13.5% | -- |

Per-asset C-vs-B: GOOGL +11.9%, NVDA +1.0%, TSLA +0.4%. Leave-one-out:
drop GOOGL -> +0.70%; drop NVDA -> +6.16%; drop TSLA -> +6.43%.
Pooled MSE ordering: A (cash-only) 1.71e-11 < HAR 1.73e-11 < B 1.76e-11
< C 1.80e-11 < PERSIST 2.53e-11. Contemporaneous RV correlation
(perp `x_rv` vs cash 5-min RV): NVDA 0.86, TSLA 0.80, GOOGL 0.68.

### G.8 Workshop benchmark full pooled table

`workshop_benchmark/out/pooled_full.csv`; pooled %MSE difference,
paired day-block bootstrap (500 reps), 37 test dates, 177,735 rows.

| Comparison | Model | Pooled | 95% CI | Assets better |
|---|---|---|---|---|
| U vs XP | ridge | -1.09% | [-1.34, -0.79] | 16/17 |
| Z vs U | ridge | -0.06% | [-0.30, +0.24] | 9/17 |
| realZ vs scramZ | ridge | -0.17% | [-0.32, -0.07] | 11/17 |
| U vs XP | hgb | -1.44% | [-3.29, +0.92] | 13/17 |
| Z vs U | hgb | +0.06% | [-2.31, +1.90] | 6/17 |
| realZ vs scramZ | hgb | -1.43% | [-3.08, -0.05] | 9/17 |
| persist vs ridge XP | -- | +33.5% | [+27.8, +37.9] | 0/17 |
| har_lin vs ridge XP | -- | +4.59% | [+3.85, +5.42] | 0/17 |
| hgb XP vs ridge XP | -- | +4.73% | [-5.88, +15.6] | 6/17 |

Per-asset ridge U-vs-XP range: median -1.05%, min -2.57%, max
+0.94%. Per-asset realZ-vs-scramZ range: min -2.14% (SKHX), max
+0.95% (SPCX); SKHX -2.1% and SNDK -1.0% favor real; SPCX +0.95%,
CRCL +0.33%, NBIS +0.08% favor placebo. HGB per-asset spread is
unstable (-9.9% to +4.0%).

## H. Reproduction

All commands run from the repository root unless noted; each study
is self-contained under `network_study/`. Dependencies:
`requirements.txt` (pandas, numpy, pyarrow, scikit-learn,
scipy, duckdb for validation).

```bash
# Original panel: extract -> validate -> features (3 shards) ->
# cluster -> predict -> pool
cd network_study && ./run_all.sh

# Audited workshop benchmark (reads prior artifacts read-only)
cd network_study/workshop_benchmark && ./run_all.sh   # bench.py -> metrics.py

# Nine-name holdout (extract steps are comments in run_all.sh;
# HF snapshot only, resumable per-day)
cd network_study/archival_new_names && bash run_all.sh

# Horizon checks (local data only)
cd network_study/archival_new_names/horizon_robustness && bash run_all.sh

# June replication (local files only; extraction commands preserved
# as comments)
cd network_study/earlier_period_replication && bash run_all.sh

# Peer-vol control
cd network_study/peer_factor_robustness && bash run_all.sh

# Boosted trees
cd network_study/boosted_wallet_benchmark && bash run_all.sh

# Cash pilot
cd network_study/cross_market_pilot && bash run_all.sh   # pilot.py -> analyze.py
```

Smoke variants exist for quick checks (`workshop_benchmark` accepts
`--coins NVDA TSLA GOOGL --tag smoke`; earlier-period and holdout
protocols document their smoke paths). The prospective collector is
invoked manually per UTC day:
`python -m hlcol.cli collect --coins all --minutes 1440 --out
raw/run-YYYY-MM-DD` from `network_study/fresh_perp_replication/collector/`.
