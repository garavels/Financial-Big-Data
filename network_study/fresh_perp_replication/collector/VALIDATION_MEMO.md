# VALIDATION MEMO — hlcol collector (TEST ONLY)

Date: 2026-12-03. Scope: build + validate only. **No deployment, no
scheduling, no ongoing collection, no forecast scoring.**

## 1. What was verified live (bounded 5-min smoke, 2026-12-03)

Command: `python -m hlcol.cli smoke --minutes 5` → NVDA/TSLA/GOOGL,
WS `trades` + `l2Book` (1s throttle), REST `candleSnapshot` 1m (20s poll).
Capture: `hlcol/raw_smoke/` (git-ignored via `raw*/`), 101 KB, 0 corrupt,
0 dup drops, 0 reconnect gaps.

| check | result |
|---|---|
| WS trades captured | 535 rows (NVDA 263, GOOGL 189, TSLA 83), `last_trade_age` ≤ 4.2 s at end |
| l2Book captured | 75 snapshots (25/coin ≈ 1 per 12 s — upstream cadence is change-driven, slower than the 1 s throttle for these perps) |
| closed 1m candles | 45 rows (15/coin; lookback window pulls trailing bars, dedup by `t_open`) |
| **WS-vs-candle agreement, fully covered minutes** | **exact**: trade `n` equal, volume equal to ~1e-13 for every covered minute, all 3 coins |
| WS trade px inside candle [l,h] | 100% |
| boundary minutes | only mismatches: first partial minute (WS connected mid-minute → fewer trades), last minute (candle not yet closed). Not data errors. |

Conclusion: on minutes fully inside the capture window, **WS `trades`
and REST `candleSnapshot` are numerically identical** for n, volume, and
price range. This is evidence of internal consistency of the official
endpoints, **not** equivalence with the Hydromancer reservoir schema —
that remains a flagged measurement break (`trades_ws_only` variant).

## 2. Semantics confirmed vs assumed

Confirmed empirically:
- `trades` msg: `{channel:"trades", data:[{coin,side,px,sz,time(ms),hash,tid,users:[a,b]}]}`; `users` order treated as `(buyer,seller)` is **INFERRED, flagged `unverified_AB_ba`** in every record.
- `side` ∈ {"A","B"} meaning **unverified** (recorded raw).
- `l2Book`: `data.levels=[[bids],[asks]]`, each level `{px,sz,n}`; `n` = order count at level. Top-20 kept (`TOP_LEVELS`), matching reservoir depth claim.
- `candleSnapshot` `T` = **last ms INCLUSIVE** (span 59999, not 60000). Fixed in `integrity_check`; all 45 smoke candles now pass.
- `tid` is the exchange dedup key; `hash`+`tid`+`coin` used.

Not verified (documented, not assumed):
- Whether WS `trades` delivers *every* fill vs. aggregated prints — the
  n/volume match with candles on covered minutes is strong evidence it does,
  but candle `n` semantics (fills vs. prints) are themselves unverified.
- `users[]` ordering ↔ buyer/seller; `side` A/B ↔ buy/sell.
- l2Book snapshot frequency guarantees (observed ~12 s/coin; no SLA).
- Behaviour under >5000-bar candle retention for gap recovery (see §5).

## 3. Design properties implemented

- UTC-partitioned parquet: `<kind>/date=YYYY-MM-DD/part-<run>-<seq>.parquet`, tmp→`os.replace` atomic; `manifest.jsonl` audit line per part.
- Dedup by exchange key (`tid` for trades, `coin+t_open` candles, `coin+ts` books); in-memory key set per (kind,date); `dropped_dup` counter.
- Reconnect: exponential backoff (1,2,5,15,30 s), resubscribe all coins, explicit `gap` records with `conn_since`/`from_ms`/`to_ms` and coin list.
- Stale vs gap separation: `health` records list `stale_coins`/`never`-seen coins on ping timeout; gap records only on actual recv/connect errors — a quiet coin is *stale*, not a *gap*.
- Integrity checks per record (`ts_out_of_window`, `users_incomplete`, `nonpositive_px_sz`, `empty_book_side`, `crossed_book`, `candle_not_closed`, `candle_span_not_1m`) → violation counters in `health.json`.
- Bounded: `MAX_STORE_BYTES` (2 GiB/run dir, `DiskLimit` raised), `FLUSH_ROWS`/`FLUSH_SEC` batching, `--minutes` hard stop, KeyboardInterrupt-safe.
- Pseudonyms: `pseudo(addr)` = sha256(salt+lower(addr))[:16]; raw addresses never written; salt local-only. Smoke parquet contains only pseudonyms.
- Coin universe: `COINS` = union orig-17 + top-25-new = **26 instruments** (SPCX retained in primary-17; SKHY excluded as SKHX-duplicate suspect).

## 4. Unit tests

`tests/test_core.py` — 8 tests, all pass via `python -m hlcol.cli test`:
duplicate dedup, UTC boundary partitioning (2025-12-31/2026-01-01 split),
empty/crossed book, candle closed/span/not-closed, gap record, corrupt
JSON counter, disk limit. Reconnect path exercised only implicitly
(backoff logic is simple; no live-fault injection in smoke).

## 5. Resource estimate (26 coins, continuous)

Observed smoke rates scaled (top-3 names are above-median activity):

| stream | rate | est. daily rows | est. daily bytes (parquet) |
|---|---|---|---|
| trades | ~0.1–2/s/coin | 0.3–4M | 20–250 MB |
| books @≤1/s | change-driven ~0.08/s/coin | ~180k | ~150–400 MB (20-level depth) |
| candles | 26×1440 closed bars | 37k | <5 MB |
| **total** | | | **≈0.3–0.7 GB/day → 30 d ≈ 10–20 GB** |

Per bounded run the 2 GiB cap ≈ 3–6 days at this rate; operational plan
uses ≤24 h runs so cap is never approached. RAM trivial (row buffers).
Bandwidth trivial. Single WS connection + 1 REST poll/20 s per coin-set.

## 6. Operational plan (no daemon)

- Manual bounded invocations: `python -m hlcol.cli collect --coins all
  --minutes 1440 --out raw/run-YYYY-MM-DD` once per UTC day (or fewer,
  longer runs within cap). No cron/launchd — per constraints.
- Candle recovery: `candleSnapshot` lookback is bounded by API retention
  (~5000 bars ≈ 3.5 days of 1m). Recovery window for missed bars is
  therefore **≤3 days**; older gaps are permanent → gap flags stand.
- Restart safety: rerun same `--out` resumes partition dirs; dedup keys
  are per-process so cross-run duplicates rely on `tid`/`t_open` keys —
  **limitation**: `seen` sets are in-memory per Store instance; a new
  process re-adding the same day could duplicate rows across parts.
  Mitigation for eval: dedup at analysis time on exchange keys (cheap,
  documented in protocol).

## 7. Prespecified qualification gate (frozen BEFORE any scoring)

Per UTC day × coin, using only collected data:

1. **Candle coverage**: ≥95% of that day's 1m bars present as `closed`
   candles (denominator 1440; coins with exchange halts documented
   separately — none expected for these perps).
2. **WS gap budget**: total `gap`-record downtime <2% of wall-clock per
   day; no single gap >30 min without a documented reconnect cause.
3. **Dedup/integrity**: `dropped_dup` <1% of adds; zero
   `crossed_book`/`nonpositive_px_sz`/`ts_out_of_window` violations
   (empty_book_side tolerated ≤0.1% — thin books occur).
4. **Stale-vs-gap audit**: every `stale` coin-minute must be explainable
   by either (a) zero trades in trailing window or (b) a `gap` record —
   unexplained stale >5 min/day fails the day.

**Insufficient-data rule**: coin-days failing gate items 1–2 are excluded
from that day's cross-section (documented, not imputed). If >20% of
coin-days in the 30-day window fail, the window is declared insufficient
and **no forecast scoring is run** — result reported as data-insufficient,
not as a null.

## 8. Prospective evaluation plan (frozen)

- **Primary window**: 30 fixed consecutive UTC days starting the first
  full UTC day after collector qualification passes the §7 gate on a
  48-h dry run. No optional stopping; window fixed in advance.
- Analysis uses only days passing §7; per-name completeness reported.
- Power context (from `../power_curve.csv`): 30 days is below the
  ~45–90 d needed for the Z-vs-U 1% MSE contrast — this window supports
  the **trades-only U/activity replication** and pipeline validation;
  topology claims require extending accrual to ≥60 d before scoring Z.
- Dry-run transforms on old reservoir samples only for schema checks —
  no fresh outcomes touched.

## 9. Could not verify / open risks

- `users[]` buyer/seller ordering and `side` semantics → all records
  carry `unverified_*` flags; affects Z edge direction only if order
  matters (network is undirected for our features — low impact, noted).
- Whether WS `trades` includes *all* trade types the reservoir counted
  (e.g., TWAP/sub-account fills) — candle n/vol match suggests parity
  for these coins but not proven for all 26.
- l2Book cadence SLA unknown; X features requiring dense book sampling
  may need the REST `l2Book` snapshot endpoint as backup (not wired).
- Multi-day soak (reconnect under real faults, UTC rollover with live
  data, disk-cap behaviour) untested — smoke was 5 min, single day.
- No test of `collect` command itself (only `smoke` path exercised;
  they share `_ws_loop`/`_candle_loop`).
