"""Sharded resumable extractor for the earlier-period replication.

Reuses network_study/extract.py processors verbatim (identical
normalization) with config.DATA patched to this folder's isolated
output. config.COINS is already the original 17.

Date plan (UTC): fills 2026-04-29..2026-06-30; books+candles
2026-04-29..2026-07-01 (July-1 books/candles only so June-30 late
target windows aren't truncated; fills stop at Jun 30).

Shard: python extract_early.py <kind> <i> <n> [workers]
Logs progress + measured throughput to extract_<kind>_s<i>.log.
"""
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
NS = HERE.parent
sys.path.insert(0, str(NS))

OUT = HERE / "data" / "clean" / "hyperliquid"
KIND_END = {"fills": "2026-06-30", "books": "2026-07-01",
            "candles": "2026-07-01"}
START = "2026-04-29"

import config  # noqa: E402
config.DATA = OUT
assert len(config.COINS) == 17

import extract  # noqa: E402  (binds patched DATA at import)


def dates_for(kind):
    a, b = date.fromisoformat(START), date.fromisoformat(KIND_END[kind])
    while a <= b:
        yield a.isoformat()
        a += timedelta(days=1)


def run_kind(kind, shard_i=0, nshards=1, workers=6):
    fn = extract.PROCESSORS[kind]
    sub = OUT / kind
    sub.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    todo, skip = [], 0
    for j, d in enumerate(dates_for(kind)):
        if j % nshards != shard_i:
            continue
        exp = sub / f"{kind}_{d}.parquet"
        if exp.exists() and exp.stat().st_size > 0:
            skip += 1
            continue
        todo.append(d)
    print(f"[{kind} s{shard_i}/{nshards}] todo={len(todo)} "
          f"skip={skip} workers={workers}", flush=True)
    done = fail = 0
    bytes_done = 0
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(fn, d): d for d in todo}
        for fu in as_completed(futs):
            d = futs[fu]
            try:
                msg = fu.result()
                if "EMPTY" in msg or "ERR" in msg:
                    fail += 1
                    print(f"  [{kind}] {msg}", flush=True)
                else:
                    done += 1
                    fp = sub / f"{kind}_{d}.parquet"
                    if fp.exists():
                        bytes_done += fp.stat().st_size
            except Exception as e:
                fail += 1
                print(f"  [{kind}] {d} FAIL {type(e).__name__} "
                      f"{str(e)[:100]}", flush=True)
            el = time.time() - t0
            rate = done / max(el, 1)
            eta = (len(todo) - done - fail) / max(rate, 1e-6) / 60
            print(f"  [{kind} s{shard_i}] {done+fail}/{len(todo)} "
                  f"({el:.0f}s, {rate:.2f} f/min, ETA {eta:.0f}m, "
                  f"out {bytes_done/1e6:.0f}MB)", flush=True)
    print(f"[{kind} s{shard_i}] FINISH done={done} fail={fail} "
          f"skip={skip} ({time.time()-t0:.0f}s)", flush=True)
    return fail


if __name__ == "__main__":
    kind = sys.argv[1] if len(sys.argv) > 1 else "fills"
    i = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    n = int(sys.argv[3]) if len(sys.argv) > 3 else 1
    w = int(sys.argv[4]) if len(sys.argv) > 4 else 6
    sys.exit(1 if run_kind(kind, i, n, w) else 0)
