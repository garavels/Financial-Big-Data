# Fresh perp replication — feasibility & power checkpoint protocol

Frozen 2026-12-03 BEFORE any post-2026-11-17 scoring. All work under
`network_study/fresh_perp_replication/`; prior artifacts untouched.
Nothing post-Nov-17 has been scored.

## 1. Data feasibility (verified)

| input | source | post-11-17 status |
|---|---|---|
| fills, both wallet sides | Hydromancer `fills_perp` | **ENDS 2026-11-17** (365 daily files verified via HF API; static 1-yr snapshot, CC-BY-4.0) |
| L2 book snapshots | Hydromancer `orderbooks_perps` | **ENDS 2026-11-17** (338 files; starts 2025-12-15) |
| 1m candles | Hydromancer `candles_1m` | **ENDS 2026-11-17**; HL API `candleSnapshot` serves only ~5000-bar retention → 1m available ~Dec 1+; **gap 11-18→~11-30 unrecoverable retroactively**; 1h candles reach back ≥5mo (reconciliation path) |
| fills w/ wallets, prospective | **HL WebSocket `trades` channel** | **VERIFIED LIVE**: returns `users:[buyer,seller]` + `tid`, `side`(A/B), `px`,`sz`,`time`,`hash` — both addresses, free, no auth |
| book snapshots, prospective | HL WS `l2Book` channel | available live (snapshot feed; historical depth TBD) |
| candles, prospective | HL API `candleSnapshot` | free, verified |

**Reconciliation**: no temporal overlap exists between reservoir
(≤11-17) and live WS/API (>~11-30) → wallet-pair semantics
(`users[]` order, side A/B mapping, dedup to 2-row fills) CANNOT be
empirically reconciled until a future overlapping source appears.
Mitigation: integrity checks at collection (pairing rate, self-trade
rate, notional-vs-candle conservation) + keep raw WS records.

**Measurement break**: WS `trades` is a different provider/schema than
reservoir `fills_perp` → treat as measurement-break candidate; the
trades-only degraded design is NOT a silent substitute — it is named
`trades_ws_only` and excludes book-derived X cols.

## 2. What can actually run

- **Full replication (X+U+Z)**: only PROSPECTIVELY — requires WS
  collector accrual for all cohort coins (trades channel per coin or
  all-market) + l2Book + candles. Est. collection: **≥45–90 days**
  (see §3). Cannot start scoring until accrual complete.
- **Cohort top-25**: defined on old data only (`cohort_top25.csv`);
  membership frozen pre-window, no label/coverage-after-window info used.
- **Power analysis**: DONE on old data (`power_curve.csv`).
- **NOT runnable now**: any post-11-17 outcome scoring; book-feature
  replication (no historical books post-11-17 even prospectively
  unless l2Book WS accrues); retroactive fills.

## 3. Power analysis (old days only)

Daily asset-equal relative-MSE series from workshop locked test
(37 days, retrospective) → moving-block bootstrap, common days across
names. Required fixed test-window L for 95% CI half-width ≤0.5%
(detect 1% asset-equal MSE reduction with margin) / ≤1.0% (barely):

| contrast | block=1 | block=5 | block=10 |
|---|---|---|---|
| Z vs U (topology q) thr 0.5% | 90d | **45d** | 30d |
| Z vs U thr 1.0% | 21d | 14d | 7d |
| U vs X+ thr 0.5% | 21d | 21d | 14d |
| Z vs scr thr 0.5% | 21d | 14d | 14d |

**Binding constraint = topology-vs-activity contrast: ~45 days
(block=5), up to 90 days conservative (block=1).** Recommend
prospective accrual target **≥60 trading days (~12 weeks)** to keep
margin under block-length uncertainty, then score once.

Caveats: 37-day retrospective window; assumes prospective period
resembles it; daily-effect sd estimated with noise; block=5/10 CIs
rest on few effective blocks.

## 4. Cohort (secondary, robustness)

Screened 122 `xyz:` coins; ranked by median daily notional over
30 UTC days ending 2026-11-17 (candle `volume×close` = quote notional,
verified ratio 1.000 vs fills on NVDA minute level; fills-level scan
prepared but remote IO impractical — flagged).

Rules: listed single-stock operating cos only (US + foreign-listed);
exclude index/ETF/commodity/FX/crypto/pre-IPO; dedup probable
duplicates (SKHY≈SKHX flagged, excluded pending ID); coverage rule
≥25/30 days AND ≥300 median 1m bars/day.

Result (`cohort_top25.csv`): 25 names = 16 of orig-17 (SPCX excluded —
SpaceX private/pre-IPO, stays in primary-17) + 9 new: SMSN, MSTR,
MRVL, MRNA, CBRS, KIOXIA, COIN, LITE, RKLB. Sector: semis 9,
bigtech 5, crypto-adj 4, datacenter 2, others 5. Korea/Asia names:
SKHX, SMSN, KIOXIA (concentration flag). Alternates if SKHY verified
distinct: SKHY (89M, would rank #5), PLTR, BE, ORCL, AVGO...

Coverage uncertainty: candle bars ≠ fill density; names with
med_bars ~960-1,300 may have sparse-trade minutes → degenerate
networks possible; verify fill counts per coin before locking cohort
(requires fills scan — deferred, ~30-60min remote IO).

## 5. Proposed next step (needs approval)

Deploy WS collector (`wss://api.hyperliquid.xyz/ws`) subscribing
`trades` for the 25 cohort coins + `l2Book` + poll `candleSnapshot`,
writing raw parquet daily. After ≥60 trading days accrual → run
replication with the workshop_benchmark protocol on fresh outcomes.
Estimated effort: collector ~1-2 days dev + monitoring; no cost.
