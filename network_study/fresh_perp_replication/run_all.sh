#!/usr/bin/env bash
# Feasibility & power checkpoint entry point (no post-11-17 scoring).
set -euo pipefail
cd "$(dirname "$0")"
PY=../../.venv/bin/python

$PY screen_notional.py  # remote candle scan (~1min) - skip if parquet exists
$PY cohort.py    # classify + top-25 from out/daily_notional_30d.parquet
$PY power.py     # power curve from workshop_benchmark/out/preds_full.parquet
