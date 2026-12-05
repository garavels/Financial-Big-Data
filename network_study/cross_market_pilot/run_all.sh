#!/usr/bin/env bash
# Cross-market volatility pilot entry point.
# Isolated under cross_market_pilot/; reads local cash parquets +
# cached perp features. See protocol.md (frozen before scoring).
set -euo pipefail
cd "$(dirname "$0")"
PY=../../.venv/bin/python

$PY pilot.py     # build panel, tune on train/val, frozen holdout preds
$PY analyze.py   # primary endpoint + bootstrap + secondaries
