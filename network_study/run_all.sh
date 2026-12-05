#!/bin/bash
# Full pipeline: extract -> validate -> features -> cluster -> predict -> pool
set -e
cd "$(dirname "$0")"
PY=../.venv/bin/python
NSH=3   # parallel feature shards (memory-bound)

echo "=== extract ==="
$PY extract.py all 10

echo "=== validate ==="
$PY validate.py

echo "=== features ($NSH shards) ==="
for i in $(seq 0 $((NSH-1))); do
  $PY features.py shard $i $NSH > features_shard_$i.log 2>&1 &
done
wait

echo "=== placebo features ($NSH shards) ==="
for i in $(seq 0 $((NSH-1))); do
  $PY features.py placebo 0 $i $NSH > features_plac_shard_$i.log 2>&1 &
done
wait

echo "=== cluster ==="
$PY cluster.py

echo "=== predict ==="
$PY predict.py all

echo "=== pool ==="
$PY pool.py

echo "=== done ==="
