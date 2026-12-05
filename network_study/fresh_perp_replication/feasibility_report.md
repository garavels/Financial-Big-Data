# Fresh replication — feasibility & power checkpoint report

Date: 2026-12-03. Scope: blinded feasibility + power ONLY; zero
post-2026-11-17 observations scored. Isolated under
`network_study/fresh_perp_replication/`; prior work untouched.

## Verdict

**Full 17-name replication is NOT runnable retroactively — it is
prospectively feasible at zero cost via Hyperliquid WebSocket.**
Recommended accrual: ≥60 trading days (~12 weeks) per power analysis,
then score once. Secondary top-25 cohort defined and frozen.

## 1. Data-source findings (all verified live)

- **Hydromancer reservoir is a fixed snapshot**: HF API confirms
  365 daily files per config ending exactly 2026-11-17 (candles,
  fills_perp/xyz, orderbooks_perps last file = `*_2026-11-17`).
  License CC-BY-4.0, lastModified 2026-11-19. No post-window data.
- **No other free bulk provider** of wallet-known matched fills found:
  HF search surfaced only stale (≤Oct-2025) or aggregate-feature
  datasets (QuantFeatures = precomputed 10-min features, no wallet
  identity; ironflow trades ends 2026-09-03).
- **HL native API (free, no auth)**:
  - `candleSnapshot`: 1m retention ≈ 5000 bars → serves ~Dec 1 onward;
    probing shows 2026-11-18→11-30 returns EMPTY → **1m candle gap
    11-18→~11-30 unrecoverable**; 1h candles reach ≥5 months back
    (usable for reconciliation/resampling).
  - `l2Book`: current snapshot only, no history.
  - No bulk historical fills endpoint.
- **HL WebSocket `trades` channel — VERIFIED LIVE**: stream includes
  `users:[addr1,addr2]` (both counterparties), `tid`, `side` (A/B),
  `px`,`sz`,`time`,`hash`. This is sufficient to rebuild U and Z
  prospectively at zero cost. `l2Book` WS channel exists for books.

## 2. Measurement-break / reconciliation status

- Reservoir `fills_perp` (2 rows/trade, buy/sell address columns)
  vs WS `trades` (1 row/trade, users pair, A/B side): **different
  schema AND provider, no temporal overlap** → cannot empirically
  reconcile `users[]` ordering or side semantics until an overlapping
  source exists. Mitigation: collection-time integrity checks
  (pairing completeness, self-trade rate, notional-vs-candle
  conservation) + raw retention. Flagged as measurement-break
  candidate; trades-only variant named `trades_ws_only` explicitly,
  not a silent replacement.

## 3. Power analysis (old data only — workshop locked test, 37 days)

Daily asset-equal rel-MSE series → moving-block bootstrap over common
days. Window L needed for 95% half-CI ≤0.5% (detect 1% effect w/
margin):

| contrast | b=1 | b=5 | b=10 |
|---|---|---|---|
| **Z vs U** (topology) | 90d | **45d** | 30d |
| U vs X+ | 21d | 21d | 14d |
| Z vs scrambled | 21d | 14d | 14d |

Binding: topology-vs-activity needs **~45d (mid) to 90d (conservative)**.
Recommend **≥60 trading days accrual** for margin. Secondary
contrasts are cheaper (14–21d) if scope narrows.

## 4. Cohort (secondary robustness) — frozen

122 xyz coins screened; ranked by median daily notional, 30 UTC days
ending 2026-11-17 (candle volume×close; verified = fills notional
ratio 1.000 on NVDA). Rules: listed single-stock cos only; excluded
indices (XYZ100/SP500/JP225/NIFTY/KR200), ETFs/baskets (SOXL/KORU/
EWY/SMH/TLT/XLE/URNM/EWJ/EWT/XBI/MAGS/DRAM/SNXX/STRC...), commodities
+FX (CL/BRENTOIL/SILVER/GOLD/NATGAS/COPPER/PLATINUM/PALLADIUM/JPY/
EUR/GBP), pre-IPO/private (SPCX/UNITREE/ANT/ZHIPU/CXMT/MINIMAX/
SHEIN/OURA), probable dup SKHY≈SKHX (excluded pending ID).

**Top-25** (`cohort_top25.csv`): 16/17 orig names (SPCX out — private)
+ 9 new: SMSN, MSTR, MRVL, MRNA, CBRS (Nasdaq-listed 2026-05-14,
verified), KIOXIA, COIN, LITE, RKLB. Sector mix: semis 9, bigtech 5,
crypto-adj 4, datacenter 2, misc 5; Korea/Asia names SKHX/SMSN/
KIOXIA flagged for concentration. Alternates: SKHY (if distinct,
89M → rank #5), PLTR, BE, ORCL, AVGO, IREN, DELL, ARM, TSM, BB, BABA,
WDC, ASML, HIMS, NFLX, LLY, AMAT, NET, GME, CRWD, QCOM...

Coverage uncertainty: candle bars proxy activity, not fill density;
fills-level per-coin verification deferred (remote fills scan >19min
killed; query prepared). Coverage rule frozen: ≥25/30 days AND
≥300 median 1m bars/day.

## 5. Runnable components

| component | status |
|---|---|
| Cohort definition | DONE (frozen) |
| Power analysis | DONE |
| Prospective WS collector | spec'd; needs build+deploy approval |
| Post-11-17 scoring | BLOCKED until accrual ≥60d |
| Retroactive replication | IMPOSSIBLE (no fills/books source) |
| trades-only degraded variant | possible but explicitly separate; not recommended as replication |

## Blockers / unverified

- `users[]` ordering & A/B side semantics unverified (no overlap) —
  mitigated by integrity checks at collection.
- l2Book WS history depth/rate limits unverified.
- Fill-count coverage for new cohort names unverified (candles proxy).
- Power extrapolation assumes prospective ≈ retrospective vol-of-effect.
- Whether Hydromancer releases a second snapshot — watch item only.
