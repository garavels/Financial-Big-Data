# Data

## Sources and attribution

| Source | What it is | License / access | Coverage used |
|---|---|---|---|
| `Hydromancer/hyperliquid-reservoir` on Hugging Face | Public daily parquet snapshot of Hyperliquid market data: `fills_perp/xyz/` (per-fill rows, both wallet sides), `orderbooks_perps/` (L2 snapshots), `candles_1m/` (1-min OHLCV) | CC-BY-4.0, public, no auth; **static snapshot ending 2026-11-17** | All perp experiments |
| `syncster-data/historical-market-data` on Hugging Face | 1-minute OHLCV bars for US stocks | Public HF dataset (per [pilot protocol](../../network_study/cross_market_pilot/protocol.md)) | Pilot only: NVDA, TSLA, GOOGL |
| Hyperliquid native API + WebSocket | `candleSnapshot` REST, `trades` and `l2Book` WS channels at `api.hyperliquid.xyz` | Free, no auth; prospective only | Collector workstream (`hlcol`) |

Repository layout produced by extraction (all under `data/clean/hyperliquid/`
for the original 17 names; mirrored under each subproject's own `data/` for
the holdout/replication panels):

```
fills/fills_YYYY-MM-DD.parquet    # fill rows, coin-filtered, both sides
books/books_YYYY-MM-DD.parquet    # top-of-book + top-5 depth per snapshot
candles/candles_YYYY-MM-DD.parquet# 1-min OHLCV
features/features_{TAG}[_placebo].parquet  # 5-min X/U/Z matrix + targets
features/trades_{TAG}.parquet     # deduplicated trade table (placebo input)
```

## Equity perps vs underlying stocks

These are different instruments and the docs keep them separate:

- **`xyz:` equity perpetuals** are Hyperliquid perpetual futures that track
  single stocks. They trade ~24/7 on-chain — including nights and weekends
  (weekend fills = 12.5% of all fill rows; US cash-hours share = 36.4%,
  [validation_summary.md](../../network_study/validation_summary.md)).
  Prices can deviate from the stock (a `basis` feature measures this).
- **Underlying stocks** appear only in the
  [cross-market pilot](../../network_study/cross_market_pilot/), as 1-minute
  bars restricted to the US regular session (13:30–20:00 UTC).

## What wallet IDs and order books let us observe

- **Fills (`fills_perp`)**: every executed trade appears as rows carrying
  `address` (wallet), `side`, `price`, `size`, `timestamp`, `trade_id`,
  `crossed`, `is_liquidation`, `direction`, `start_position`. Validation
  confirmed each `trade_id` has exactly 2 rows (buyer + seller), so both
  counterparties are observable per trade — 94,011,040 unique trades in the
  analysis window.
- **Wallet IDs → U features**: per-5-min aggregates of wallet activity —
  active-wallet count, volume HHI, top-1/top-5 shares, position churn,
  taker/maker HHI, trade-size stats (`analysis_common.U_COLS`).
- **Wallet IDs → Z features**: a weighted counterparty network over the
  trailing 60 minutes — degree/eigenvector-centrality distribution,
  centrality-weighted OFI, assortativity, clustering, components, edge
  persistence (`features.py`, `Z_COLS`). The placebo variant permutes
  *seller* wallet codes within each window, preserving marginals but
  destroying pairing.
- **Order books (`orderbooks_perps`)**: top-of-book plus top-5 depth per
  snapshot → best bid/ask, spread, book imbalance, mid price. Mids feed
  `x_rv`, returns, and both forecast targets.
- **Candles (`candles_1m`)**: OHLCV used for validation and as a price
  fallback; last-trade vs candle-close agreed to p99 ≤ 5e-4.

**Limits**: wallet addresses are pseudonymous — no identity, no intent, no
order types beyond prints, no cross-venue view. `start_position` hints at
positions but is not a position series. Reservoir book cadence and fill
pairing semantics are `unverified_*` (inherited; flagged in the collector
memo). Order-book snapshots are ~1/min-ish change-driven, not tick data.

## Sample dates and asset coverage

| Panel | Names | Data window (UTC) | Role |
|---|---|---|---|
| Original 17 | NVDA TSLA GOOGL INTC AMD MU AAPL MSFT AMZN META HOOD SNDK SKHX CRCL SPCX NBIS CRWV (`xyz:`) | fills/books/candles 2026-07-18→11-17; analysis 07-20→11-17 (121 days + 2 warmup) | Development + locked test 2026-10-12→11-17 |
| New 9 | SMSN MSTR MRVL MRNA CBRS KIOXIA COIN LITE RKLB (`xyz:`) | same window | Cross-name holdout, same test dates |
| Early replication | 15 of orig-17 (SPCX, NBIS ineligible) | fills 04-29→06-30; books/candles →07-01 | Train May, test June |
| Stock pilot | NVDA TSLA GOOGL (cash) | overlap 2026-07-20→10-23, 69 sessions | Cross-market check |
 Prospective collector | 26-name union (orig-17 ∪ top-25) | WS accrual from 2026-12-03; 48-h qualification run only so far | Future replication |

Per-coin feature grids: 34,848 five-minute bins per name over the 121-day
window; locked test = 10,455 bins/name (37 days).

## Missing data and caveats

- `books_2026-06-18.parquet` never materialized for the early panel (HF
  timeouts) → June test uses 29 common dates, not 30.
- MRNA listed ~2026-08-19 (usable from then); SPCX first fill 2026-05-17
  and NBIS 2026-06-09 → both failed May-train eligibility in the early
  replication. Listing effects, not outcome-driven exclusions.
- 8 day-files in the archival panel initially timed out; recovered by
  `retry_missing.py` (final state 123/123 for all three streams).
- Candle gaps exist for thinner names (worst: CRWV max 172-min gap) → some
  target bins are stale-price RV; book-minute coverage masks handle this
  in the holdout/replication benches.
- Reservoir ends 2026-11-17. HL's own 1m candle API has ~5000-bar retention
  → the 2026-11-18→~11-30 1m gap is unrecoverable retroactively; only
  prospective WS accrual covers it.
- **Overnight/weekend trades exist in the data** (perps trade ~24/7), but
  their *separate* predictive value was **not tested** — `us_open` is only
  a coarse same-bin control. This is a known open question, not a result.
- One corrupt book row (MRNA 2026-08-19 13:42, empty ask side) was dropped
  in `build_features.py`; verified as the only invalid quote row across
  the archival panel.

## Obtaining inputs

Everything historical comes from the public HF reservoir — no keys needed.
Extraction is per-day, resumable, column-projected, coin-filtered at read.

```bash
cd network_study
../.venv/bin/python extract.py all 10        # orig-17, 2026-07-18..11-17

cd archival_new_names
../../.venv/bin/python extract9.py all       # new-9, same window
../../.venv/bin/python retry_missing.py      # fills timed-out day files

cd earlier_period_replication
../../.venv/bin/python extract_early.py fills 0 1 8   # or books/candles
# see LAUNCH_MANIFEST_early.json for the parallel 3-process layout
```

File URL pattern (see `config.HF_BASE` and `extract*.py`):

```
https://huggingface.co/datasets/Hydromancer/hyperliquid-reservoir/resolve/main/
  fills_perp/xyz/fills_perp_xyz_<date>.parquet
  orderbooks_perps/orderbooks_perps_<date>.parquet
  candles_1m/candles_1m_<date>.parquet
```

Cash-stock 1m parquets for the pilot live at
`network_study/cross_market_pilot/data/{NVDA,TSLA,GOOGL}_1m.parquet`
(source dataset named in `cross_market_pilot/protocol.md`; SHA256s in
`out/source_audit.csv`). Note the protocol text says
`data/stocks/1m/...` — the actual files are under `cross_market_pilot/data/`
(path label discrepancy flagged in RESULTS.md).

Prospective data (post-2026-11-17) requires the `hlcol` collector — see
[REPRODUCE.md](REPRODUCE.md) and
[`fresh_perp_replication/protocol.md`](../../network_study/fresh_perp_replication/protocol.md).
