#!/usr/bin/env bash
# Workshop benchmark entry point. Isolated under workshop_benchmark/;
# reads cached feature parquets only (no raw rebuild). See audit_protocol.md.
set -euo pipefail
cd "$(dirname "$0")"
PY=../../.venv/bin/python

# 1) smoke test (3 coins) — optional, already validated
# $PY bench.py --coins NVDA TSLA GOOGL --tag smoke

# 2) full benchmark: all 17 cached assets
$PY bench.py --tag full

# 3) placebo invariance check
$PY placebo_check.py

# 4) pooled metrics + block bootstrap
$PY metrics.py full
