#!/bin/bash
set -e
PY=../../.venv/bin/python
$PY test_tree.py
$PY run_tree.py
echo "DONE"
