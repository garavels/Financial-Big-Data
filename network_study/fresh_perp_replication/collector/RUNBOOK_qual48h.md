# RUNBOOK — 48h collector qualification run (TEST ONLY)

## What is running

A single detached, bounded `hlcol collect` process capturing public
Hyperliquid WS trades + l2Book and REST 1m candles for the 26-name
union universe (orig-17 primary ∪ top-25 new, deduped). Read-only public
endpoints; no credentials, orders, or account data. Wallet addresses are
stored only as salted pseudonyms (`0x` + sha256[:16]).

## Launch (already executed — see LAUNCH_MANIFEST_qual48h.json)

```
cd network_study/fresh_perp_replication/collector
nohup /Users/vittoriogaravelli/GitHub/GitHub/Financial-Big-Data/.venv/bin/python \
  -m hlcol.cli collect --coins all --minutes 2880 \
  --out raw/qual48h-20261203 --max-gb 20 \
  > raw/qual48h-20261203.log 2>&1 &
echo $!   # -> PID in manifest
```

- **Deadline**: process self-terminates `--minutes 2880` (48 h) after
  start; manifest records exact UTC start/end. No restart will be
  launched past the deadline.
- **Duplicate protection**: `collector.lock` in the out dir refuses a
  second run while this PID lives (exit code 3).
- **Disk cap**: `--max-gb 20` per run dir; observed smoke extrapolation
  ~0.6–1.4 GB/48 h, so cap has >10× headroom; 78 GiB free at launch.

## Monitor (no restart, read-only)

- `tail -f raw/qual48h-20261203.log` — verbose gap/reconnect prints
- `cat raw/qual48h-20261203/heartbeat.json` — rewritten ~every 30 s:
  `ts_ms`, `n_trade_total`, `n_book_total`, `n_gaps`, `stale_coins`
- `ps -p <PID>` — process alive?
- Per-stream parquet: `raw/qual48h-20261203/{trade,book,candle,gap,health}/date=YYYY-MM-DD/part-*.parquet`
- `manifest.jsonl` — one audit line per flushed part

## Stop early (manual, only if needed)

```
kill <PID>          # SIGTERM -> threads hit safe points, flush_all,
                    # health.json written, exit 0
```

SIGKILL loses only the in-memory buffer (<30 s / <20k rows); parts on
disk are atomic and complete.

## After the run: qualification gate (§7 of VALIDATION_MEMO)

```
python -m hlcol.cli qualify --dir raw/qual48h-20261203
```

Writes `qualification_report.json`: per-coin trades/books/closed-candle
counts, candle coverage vs observed window, gap totals, stale events,
dedup drops. Gate: ≥95% candle coverage/coin-day, <2% gap downtime,
dedup <1%, zero hard integrity violations. If >20% of coin-days fail →
window declared insufficient, NO forecast scoring.

## Known interruption risk: macOS sleep

If the Mac sleeps, WS receives nothing; on wake the `silent_interval`
detector records a gap spanning the sleep (last msg → first msg), so the
outage is flagged, not silent. Trades/books during sleep are **lost**
(WS has no replay); candles self-heal via REST lookback (≤~3 days
retention). Sleep settings were NOT changed — if the machine sleeps,
expect flagged gaps; do not restart past the deadline.
