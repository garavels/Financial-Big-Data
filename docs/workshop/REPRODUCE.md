# Reproduce

This page records the original static pipelines. For the pinned download,
rolling refits, paired comparisons and check commands see [ROLLING.md](ROLLING.md).
The "local" column below refers to the original research machine. A fresh
clone has no feature, book or prediction Parquets. Keep the old `out`
directories intact by using a separate checkout for the original shell drivers.

Everything runs from the repo root with the project venv at `.venv/`
(Python 3.12). All scripts are invoked as `.venv/bin/python <script>` from
their own directory — every `run_all.sh` does `cd "$(dirname "$0")"`.

## Environment

```bash
cd /path/to/Financial-Big-Data
.venv/bin/python -c "import pandas, numpy, sklearn, scipy, pyarrow, fsspec, duckdb"
# collector additionally needs: websocket-client  (.venv has it)
```

Install `requirements-workshop.txt` for the workshop or `requirements.txt`
for the workshop plus the earlier course notebooks. The scripts import
`pandas, numpy, sklearn, scipy, pyarrow, fsspec, duckdb` (core benches);
`websocket` (`hlcol` collector); `matplotlib` (figures only). No GPU, no
DB server — duckdb is embedded.

## Data requirements — what needs downloading vs what's already local

| Stage | Needs | Download? |
|---|---|---|
| workshop_benchmark | `data/clean/hyperliquid/features/*.parquet` (cached X/U/Z) | **No** — reads cache only |
| peer_factor_robustness | same cached features + `book_minutes_orig.parquet` built locally | **No** |
| boosted_wallet_benchmark | reuses peer panel rows/preds | **No** |
| horizon_robustness | `archival_new_names/data` + `out` (local) | **No** if `archival_new_names/data` present |
| cross_market_pilot | `cross_market_pilot/data/{NVDA,TSLA,GOOGL}_1m.parquet` + cached perp features | **No** if parquets present (~70 MB, from `syncster-data/historical-market-data`) |
| archival_new_names bench/metrics | `archival_new_names/data/` (~1.1 GB raw) | Only if wiped — else **no** |
| earlier_period_replication | `earlier_period_replication/data/` (~1.4 GB raw) | Only if wiped — else **no** |
| fresh_perp_replication power/cohort | `workshop_benchmark/out/preds_full.parquet` + `out/daily_notional_30d.parquet` | **No** for power; `screen_notional.py` hits HF (~1 min) only if parquet missing |
| Original PoC pipeline | `data/clean/hyperliquid/` raw fills/books/candles (~8 GB, gitignored) | Re-extract from HF if wiped |
| Prospective collector | live Hyperliquid WS + local disk | Network only; no historical download |

Raw data comes from the public HF reservoir — URLs and extraction
commands in [DATA.md](DATA.md#obtaining-inputs). Nothing requires API
keys. Do **not** copy the multi-GB parquets into docs or commits; they are
gitignored.

## Commands per experiment

Run each block from the repo root. Steps marked *(cached)* need no
download; *(extract)* re-pulls from HF only if the local `data/` dir is
missing (each extractor is resumable and skips existing day files).

### §1 Original PoC pipeline — *(extract)*

```bash
cd network_study && ./run_all.sh
# = extract.py all 10 -> validate.py -> features.py (real+placebo, 3 shards)
#   -> cluster.py -> predict.py all -> pool.py
```

Expected: `data/clean/hyperliquid/{fills,books,candles,features}/`,
`figures/network_study/{pred_results_*,boot_*,pool_pred*.csv,
placebo_compare.csv,cluster_summary.csv}`. Full pipeline is hours-scale;
the bench stages below reuse its cached features.

### §2 Workshop benchmark — *(cached)*

```bash
cd network_study/workshop_benchmark && ./run_all.sh
# = bench.py --tag full -> placebo_check.py -> metrics.py full
```

Expected in `out/`: `metrics_full.csv`, `pooled_full.csv`,
`pooled_qlike_full.csv`, `coverage_full.csv`, `cv_full.csv`,
`placebo_detail_*.csv`, `placebo_margin_check.csv`,
`preds_full.parquet`. Headline: U-vs-XP ridge −1.09% pooled.

### §3 Nine-name holdout — *(extract once, then cached)*

```bash
cd network_study/archival_new_names && ./run_all.sh
# = extract9.py all -> retry_missing.py -> coverage_audit.py
#   -> book_minutes.py -> build_features.py all
#   -> bench_holdout.py -> metrics_holdout.py
```

Expected: `out/{pooled,per_name,loo,coverage}_holdout.csv`,
`cohort_eligible.csv`, `preds_holdout.parquet`. Headline: equal-name
−1.470%.

### §4 Horizon robustness — *(cached)*

```bash
cd network_study/archival_new_names/horizon_robustness && ./run_all.sh
# = test_targets.py -> horizon_targets.py -> bench_horizons.py
#   -> parity.py (GATE: must reproduce preds_holdout) -> metrics_horizons.py
```

Expected: `summary_horizons.csv`, `per_name_horizons.csv`,
`bootstrap_horizons.csv`, `loo_horizons.csv`, `horizon_diffs.csv`,
`parity_15m.csv`, `targets_parity.csv`. `parity.py` exits non-zero on
mismatch — that is the intended gate.

### §5 Earlier-period replication — *(extract once, then cached)*

```bash
cd network_study/earlier_period_replication && ./run_all.sh
# = test_early.py -> book_minutes_early.py -> coverage_early.py
#   -> build_features_early.py all -> bench_early.py -> metrics_early.py
# (extract_early.py is separate: fills/books/candles shards per
#  LAUNCH_MANIFEST_early.json — fills w=8, books w=4, candles w=2)
```

Expected: `out_early/{pooled,per_name,loo,coverage}_early*.csv`,
`cohort_eligible_early.csv`, `common_dates.csv`. **Note:** this pipeline's
own output is the *older* +0.326% figure; the corrected May-only number
(+0.320744%) comes from §6's `metrics_peer_june15.csv` — see RESULTS.md §5.

### §6 Peer-factor robustness — *(cached)*

```bash
cd network_study/peer_factor_robustness && ./run_all.sh
# = book_minutes_orig.py -> coverage_orig.py -> test_peer.py
#   -> freeze_peer.py -> score_peer.py -> metrics_peer.py
```

Expected: `peer_fit_{june15,oct17,oct9}.pkl`,
`common_dates_*.csv`, `eigen_peer_*.csv`,
`out/{metrics,per_name,loo,nat_vs_matched}_peer_*.csv`,
`out/preds_peer_*.parquet`. Contains the corrected June number.

### §7 Boosted-tree benchmark — *(cached)*

```bash
cd network_study/boosted_wallet_benchmark && ./run_all.sh
# = test_tree.py -> run_tree.py
```

Expected: `out/{metrics,per_name,loo}_tree_{panel}.csv`,
`val_crit_{panel}.csv`, `preds_tree_{panel}.parquet`. HGB grid is frozen in
`protocol_tree.md`; single seed.

### §8 Underlying-stock pilot — *(cached, needs local cash parquets)*

```bash
cd network_study/cross_market_pilot && ./run_all.sh
# = pilot.py -> analyze.py
```

Requires `data/{NVDA,TSLA,GOOGL}_1m.parquet` (already in that dir; source +
SHA256 in `out/source_audit.csv`). If missing, re-fetch from
`syncster-data/historical-market-data` per `protocol.md`. Expected:
`out/{primary_results,diagnostics,tuning_log,loo,per_asset_mse,coverage,
source_audit}.csv`, `panel.parquet`, `holdout_preds.parquet`.

### §9 Fresh-perp replication / collector — *(power: cached; collector: live)*

```bash
cd network_study/fresh_perp_replication && ./run_all.sh
# = screen_notional.py (HF candle scan, ~1min; skipped if parquet exists)
#   -> cohort.py -> power.py   (reads workshop preds_full.parquet)
```

Collector (separate; see
[`collector/RUNBOOK_qual48h.md`](../../network_study/fresh_perp_replication/collector/RUNBOOK_qual48h.md)
and `LAUNCH_MANIFEST_qual48h.json` for the qualified launch):

```bash
cd network_study/fresh_perp_replication/collector
../../.venv/bin/python -m hlcol.cli --help   # collect.py/store.py/core.py
```

Writes UTC-partitioned parquet under its data dir; `qualify` gate compares
WS prints vs `candleSnapshot`. **Post-window scoring is not implemented** —
it is blocked on ≥60 trading days of accrual (see `power.py` output and
`protocol.md`).

## Quick sanity checks (no heavy compute)

```bash
# placebo invariance + coverage already saved:
cat network_study/workshop_benchmark/out/placebo_margin_check.csv
cat network_study/workshop_benchmark/out/coverage_full.csv | head

# parity gate artifact (must show bit-identical H15 reproduction):
cat network_study/archival_new_names/horizon_robustness/parity_15m.csv
```

## Known reproduction hazards

- **Resumable extractors** skip existing day files — a partially-downloaded
  `data/` dir will silently continue, which is intended, but a *corrupt*
  parquet is not re-fetched. `retry_missing.py` only handles missing files.
- **June-18-2026 book file is absent upstream** — early replication uses
  29 common test dates by design; do not "fix" it.
- **Single placebo seed (0)** shared across coins in §1/§2 — rerunning
  produces identical results; a different seed would need a features
  rebuild.
- **`parity.py` in horizon_robustness is a hard gate** — if it fails, the
  stored `preds_holdout.parquet` and the horizon pipeline disagree; do not
  proceed to `metrics_horizons.py`.
- Pilot protocol text references `data/stocks/1m/...`; actual files are
  `cross_market_pilot/data/*_1m.parquet` (flagged in RESULTS.md).
- Everything is single-machine CPU; the original pipeline's feature step
  is memory-bound (uses 3 shards). Benches (§2–§8) are minutes-scale.
