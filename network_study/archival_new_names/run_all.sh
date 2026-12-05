#!/usr/bin/env bash
# Archival cross-name holdout — reproducible entry point.
# Order matters: extract -> coverage freeze -> book coverage ->
# features -> score -> metrics. Steps 1-2 already completed; rerun
# only if data/ is wiped (each step skips existing outputs).
set -euo pipefail
cd "$(dirname "$0")"
PY=../../.venv/bin/python

# 1) extract fills/books/candles for the 9 names (HF reservoir,
#    column-projected, resumable). retry_missing.py handles the
#    previously timed-out day files (<=2 attempts each).
$PY extract9.py all
$PY retry_missing.py            # no-op once all day files exist

# 2) coverage audit + eligibility/usable-day freeze (coverage only,
#    BEFORE any scoring). Writes coverage_audit.csv, usable_days.csv,
#    cohort_eligible.csv. (Supersedes cohort_eligible.py.)
$PY coverage_audit.py

# 3) per-coin book-minute coverage (target-window validation)
$PY book_minutes.py             # writes book_minutes.parquet

# 4) feature frames (X/U/target; NO topology)
$PY build_features.py all

# 5) locked scoring XP vs XPU ridge (gap-safe masks applied here)
$PY bench_holdout.py            # writes out/preds_holdout.parquet

# 6) metrics: equal-name rel MSE + calendar-contiguous block
#    bootstrap (1/3/5d) + leave-one-out
$PY metrics_holdout.py          # writes out/pooled_holdout.csv etc.
