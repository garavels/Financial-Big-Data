# Equity-Perpetuals Workshop — Project Record

For the subsequent rolling-calibration experiments, see the
[run instructions](ROLLING.md) and [comparison tables](ROLLING_RESULTS.md).
The original static experiment record follows.

This directory is the durable record of the "network information in equity
perpetual futures" workshop project: what was asked, what data was used,
what was actually run, and what the saved outputs say. It links to the real
scripts, frozen protocols, result memos, and CSV/parquet artifacts in the
repo — it is not a summary of any chat.

## Research question

> Does trader **network topology** (Z — who trades with whom on
> Hyperliquid) provide useful information beyond traditional market
> microstructure (X) and individual-wallet activity features (U) when
> forecasting equity perpetuals?

All analysis is on Hyperliquid `xyz:` **equity perpetual futures** —
on-chain perpetual contracts tracking single stocks (NVDA, TSLA, …), not
the stocks themselves. See [DATA.md](DATA.md) for the perp-vs-stock
distinction and coverage.

## Plain-English roadmap

1. **Pull data.** Daily parquet snapshots of every fill (with both wallet
   addresses), L2 book snapshots, and 1-minute candles for 17 equity perps,
   2026-07-20 → 2026-11-17, from the public Hydromancer reservoir on
   Hugging Face. A separate pilot pulls 1-minute bars for the three
   underlying stocks (NVDA/TSLA/GOOGL).
2. **Build features.** Aggregate to 5-minute bins: market features (X),
   wallet-activity features (U), and a trailing-60-minute counterparty
   network (Z).
3. **Ask the first question.** Can any of this predict the next 5-minute
   return or the next 15 minutes of volatility? Answer: volatility — a
   little; returns — no.
4. **Audit, then re-test cleanly.** A locked-protocol benchmark on all 17
   names separated *wallet activity* (U) from *actual trading
   relationships* by shuffling counterparty identities (placebo). Wallet
   activity helps (~1% MSE); genuine topology adds ~nothing pooled.
5. **Stress-test generalization.** Repeat on 9 names never used in
   development (helps, ~1.5%), at horizons 5–60 min (helps, decays with
   horizon), on an earlier May→June window (null — driven by one name),
   against a peer-volatility factor (U's gain partially overlaps it), and
   with a tuned gradient-boosted tree (trees beat ridge; U becomes
   redundant).
6. **Check the other side of the trade.** Does perp information help
   forecast the *underlying stock's* volatility? No — it hurt in a 3-name
   pilot.
7. **Plan the only clean test left.** The public data ends 2026-11-17, so
   a prospective replication needs a WebSocket collector accrual (~60
   trading days recommended). Collector built and qualification-run;
   scoring is still blocked on accrual.

## Headline takeaways

- **Wallet activity (U) robustly improves 15-min volatility forecasts** on
  October names: −1.1% pooled MSE (17 names) and −1.5% equal-name MSE (9
  new names), both CIs excluding zero. It replicates across horizons and
  mostly survives a peer-volatility control — but **not** in the earlier
  May→June window (null, SKHX-driven).
- **Counterparty topology per se adds ~nothing** once activity and market
  controls are in place; scrambled-network placebos reproduce the pooled
  gain. Genuine-topology effects are coin-specific and inconsistent.
- **Returns are unpredictable** at the 5-minute horizon on every spec
  tested.
- **Perp data did not transfer to cash-stock vol forecasts** (3-name
  pilot: significantly worse).
- Full numbers, intervals, and artifact pointers: [RESULTS.md](RESULTS.md).

## Experiment index

| # | Experiment | Question (short) | Status | Detail |
|---|---|---|---|---|
| 1 | Original PoC pipeline | Do X/U/Z features or market states predict returns / 15-min RV? | Done — inconclusive for topology, small vol gain | [EXPERIMENTS.md §1](EXPERIMENTS.md#1-original-poc-pipeline-incl-5-min-return-test) |
| 2 | Workshop benchmark (17 names) | U vs X? Z vs U? Real Z vs shuffled-Z? | Done — U helps, topology ~nil pooled | [§2](EXPERIMENTS.md#2-workshop-benchmark--17-name-locked-audit) |
| 3 | Nine-new-name holdout | Does the U recipe generalize to unseen names? | Done — yes, ~−1.5% equal-name | [§3](EXPERIMENTS.md#3-archival-nine-new-name-holdout) |
| 4 | Horizon robustness | Does the U gain survive 5/30/60-min targets? | Done — yes, decays with horizon | [§4](EXPERIMENTS.md#4-horizon-robustness-560-min) |
| 5 | May→June replication | Does U help on an earlier window? | Done — null/mixed (SKHX) | [§5](EXPERIMENTS.md#5-earlier-period-replication-may-train--june-test) |
| 6 | Peer-volatility PCA + EW control | Is U's gain just a common vol factor? | Done — partial overlap, U still helps on Oct | [§6](EXPERIMENTS.md#6-peer-volatility-pca--equal-weight-control) |
| 7 | Tuned boosted-tree benchmark | Does a small tuned tree beat ridge; does U help it? | Done — trees win big in June; U redundant for trees | [§7](EXPERIMENTS.md#7-tuned-boosted-tree-benchmark) |
| 8 | Underlying-stock pilot | Do perp features help forecast cash-stock RV? | Done — no, significantly worse | [§8](EXPERIMENTS.md#8-underlying-stock-pilot) |
| 9 | Fresh-perp replication + collector | Can we get post-2026-11-17 data and score once? | Feasibility/power done; collector qualified; scoring blocked on accrual | [§9](EXPERIMENTS.md#9-fresh-perp-replication--prospective-collector) |
| — | Ideas not tested | Options strategy, overnight-trade value, nonlinear topology, … | Not run — see list | [§10](EXPERIMENTS.md#10-ideas-discussed-but-not-tested) |

## Documents

- [DATA.md](DATA.md) — sources, attribution, what the data can and cannot
  show, coverage, missing data, how to obtain inputs.
- [EXPERIMENTS.md](EXPERIMENTS.md) — one entry per analysis: question,
  inputs, target/horizon, splits, comparison, outcome, caveats, links.
- [RESULTS.md](RESULTS.md) — auditable headline numbers with exact source
  artifacts, pooled-vs-equal-name and native-vs-matched labels, and
  flagged discrepancies.
- [REPRODUCE.md](REPRODUCE.md) — exact commands, dependencies, data
  requirements, expected outputs, what runs without downloads.

## Where things live

| Area | Path |
|---|---|
| Main pipeline (extract→validate→features→cluster→predict→pool) | [`network_study/`](../../network_study/) ([REPORT.md](../../network_study/REPORT.md), [validation_summary.md](../../network_study/validation_summary.md)) |
| Workshop benchmark | [`network_study/workshop_benchmark/`](../../network_study/workshop_benchmark/) |
| Nine-name holdout + horizons | [`network_study/archival_new_names/`](../../network_study/archival_new_names/) |
| May→June replication | [`network_study/earlier_period_replication/`](../../network_study/earlier_period_replication/) |
| Peer-volatility robustness | [`network_study/peer_factor_robustness/`](../../network_study/peer_factor_robustness/) |
| Boosted-tree benchmark | [`network_study/boosted_wallet_benchmark/`](../../network_study/boosted_wallet_benchmark/) |
| Stock pilot | [`network_study/cross_market_pilot/`](../../network_study/cross_market_pilot/) |
| Prospective collector + power | [`network_study/fresh_perp_replication/`](../../network_study/fresh_perp_replication/) |
| Original-study figures/CSVs | [`figures/network_study/`](../../figures/network_study/) |
| Cleaned market data (gitignored, ~8 GB) | [`data/clean/hyperliquid/`](../../data/clean/hyperliquid/) |
