#!/bin/bash
# Peer-factor robustness: coverage -> freeze -> score -> metrics (local only)
set -e
PY=../../.venv/bin/python
$PY book_minutes_orig.py
$PY coverage_orig.py
$PY test_peer.py
$PY freeze_peer.py
$PY score_peer.py
$PY metrics_peer.py
echo "DONE"
