#!/usr/bin/env bash
# Earlier-period replication — reproducible entry point.
# Order: probe -> extract -> book coverage -> coverage freeze ->
# features -> score -> metrics. Each step skips existing outputs.
set -euo pipefail
cd "$(dirname "$0")"
PY=../../.venv/bin/python

# 0) unit checks on masks (must pass)
$PY test_early.py

# 1) schema/coin probe (lightweight, already run -> probe_early.csv)
# $PY probe_early.py

# 2) extraction (resumable; launch separately per kind in parallel:
#    fills w=8, books w=4, candles w=2 — see LAUNCH_MANIFEST_early.json)
# $PY extract_early.py fills 0 1 8 & $PY extract_early.py books 0 1 4 & \
# $PY extract_early.py candles 0 1 2 & wait

# 3) book-minute coverage (needed by coverage freeze)
$PY book_minutes_early.py       # writes book_minutes_early.parquet

# 4) coverage audit + eligibility/common-date freeze (BEFORE scoring)
$PY coverage_early.py           # writes coverage/cohort/common csvs

# 5) feature frames X/U/target for orig 17
$PY build_features_early.py all

# 6) locked scoring XP vs XPU ridge
$PY bench_early.py              # writes out_early/preds_early.parquet

# 7) metrics: equal-name rel MSE + block bootstrap + LOO
$PY metrics_early.py            # writes out_early/*_early.csv
