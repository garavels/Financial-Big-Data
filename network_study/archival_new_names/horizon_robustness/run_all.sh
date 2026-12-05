#!/usr/bin/env bash
# Horizon robustness addendum — reproducible entry point.
# Frozen per freeze.md. Uses ONLY local data under ../data + ../out.
# Order: unit check -> targets -> bench -> parity gate -> metrics.
set -euo pipefail
cd "$(dirname "$0")"
PY=../../../.venv/bin/python

# 0) unit checks on target endpoint convention (must pass)
$PY test_targets.py

# 1) targets at H=5/15/30/60 (parity vs stored fwd_rv_15m inside)
$PY horizon_targets.py           # writes targets_horizons.parquet

# 2) XP vs XPU ridge, native + matched masks
$PY bench_horizons.py            # writes preds_{native,matched}.parquet

# 3) GATE: native H=15 must reproduce ../out/preds_holdout.parquet
$PY parity.py                    # exit 1 on mismatch -> stops here

# 4) metrics: equal-name rel MSE, shared-draw block bootstrap,
#    LOO, secondary horizon diffs
$PY metrics_horizons.py          # writes summary/per_name/loo/etc csv
