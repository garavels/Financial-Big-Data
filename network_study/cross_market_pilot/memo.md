# Cross-market volatility pilot — memo

Date: 2026-12-03. Frozen protocol: `protocol.md`. Entry point:
`run_all.sh` (`pilot.py` → `analyze.py`). All work isolated under
`cross_market_pilot/`; prior study untouched.

## Design (as executed)

- Target: cash next-15-min **realized variance** (Σ squared 1-min log
  returns) at 5-min origins, 14:35–19:45 UTC, US regular sessions only.
- Panel: 12,978 rows; 69 sessions (2026-07-20→10-23); 63 origins/day;
  TSLA loses rows on its 1 incomplete session (4,284 vs 4,347).
- Split: 41 train / 14 val / 14 test days (chronological). Targets are
  session-contained → no label overlap across day boundaries (purge
  vacuous; documented in protocol).
- Family selection on B validation, asset-equal: **ridge** (4.46e-11)
  beat HGB (5.22e-11). All tuning inside train/val only; holdout scored
  once. Ridge alphas per asset: NVDA 0.3, TSLA 100, GOOGL 0.3.

## Primary result — C vs B (perp wallet activity added)

**+4.43% relative MSE — i.e., C is WORSE.** CI excludes zero:

| block | rel MSE | 95% CI | test days/blocks |
|---|---|---|---|
| 1-day | +4.43% | [+0.85%, +8.21%] | 14 / 14 |
| 5-day | +4.43% | [+1.54%, +4.77%] | 14 / 3 (coarse) |

Per-asset: GOOGL +11.9%, NVDA +1.0%, TSLA +0.4%. Leave-one-out:
drop GOOGL → +0.70%; drop NVDA → +6.16%; drop TSLA → +6.43%.
**GOOGL drives the degradation**; the other two are near-null.

## Secondary

- **B vs A: +8.17% [+3.65,+15.32]** — perp market features+basis also
  hurt vs cash-only (GOOGL +23.2% per-asset; NVDA +1.3%; TSLA ~0).
- C vs A: +13.5% (compounded harm).
- Pooled MSE: A 1.71e-11 < HAR 1.73e-11 < B 1.76e-11 < C 1.80e-11 <
  PERSIST 2.53e-11. Cash-only ridge ≈ HAR-linear > persistence.
- Contemporaneous RV correlation (diagnostic): perp x_rv vs cash 5-min
  RV = 0.86 NVDA / 0.80 TSLA / 0.68 GOOGL — series comove strongly, yet
  perp features did not transfer to cash-vol prediction OOS.

## Interpretation

Perp information did **not** improve cash-stock volatility forecasts in
this pilot — it degraded them, significantly on the primary endpoint.
Holdout vol was lower than train/val across all names; lightly
regularized fits (alpha=0.3 on NVDA/GOOGL) appear to have absorbed
perp-specific variation that did not persist. Validation itself was
mixed (TSLA C helped on val, hurt on test) — period instability, not a
stable signal. This is a pilot null/negative result, not evidence about
perp topology (Z excluded by design) or about longer samples.

## Audit / verification

- Bar timestamp = **open time** (volume bursts at 13:30/20:00 stamps).
  Cash inputs lagged one bar (close ≤ T); perp bins end ≤ T; basis uses
  perp px_last[T−5,T) vs cash close[T−1] — both known at T. SAFE.
- Source hashes in `out/source_audit.csv`; coverage in
  `out/coverage.csv`; join sizes = full panel (no perp join losses).
- Ridge emits small negative variance predictions (uncapped) — noted,
  MSE unaffected in sign but relevant if used for QLIKE downstream.

## Limitations / unverified

- 3 names × 14 test days; single seed; ridge selected (HGB lost on val).
- 5-day-block CI rests on 3 blocks — coarse; treat as sensitivity only.
- No multiplicity correction for per-name/per-set secondaries.
- Results are retrospective on this window; no untouched-data claim.
- Cannot verify whether longer windows or pooled cross-asset models
  would reverse the sign — out of pilot scope.
