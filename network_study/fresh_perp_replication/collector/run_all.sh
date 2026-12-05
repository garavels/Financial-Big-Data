#!/usr/bin/env bash
# Reproduce collector validation: unit tests -> bounded smoke -> compare.
# TEST ONLY. Captures land in hlcol/raw_smoke/ (git-ignored).
set -euo pipefail
cd "$(dirname "$0")"
PY=../../../.venv/bin/python

$PY -m unittest discover -s tests
echo "=== unit tests OK ==="

$PY -m hlcol.cli smoke --minutes "${SMOKE_MINUTES:-5}"
echo "=== smoke done ==="

$PY -m hlcol.cli validate --dir hlcol/raw_smoke
$PY -m hlcol.cli health --dir hlcol/raw_smoke
echo "=== validation report: hlcol/raw_smoke/validation_report.json ==="
