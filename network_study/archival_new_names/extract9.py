"""Sharded extractor for the 9 archival-holdout names.

Reuses network_study/extract.py processors with config patched to the
new-name universe and an isolated output dir. Skips dates whose output
already exists (resume-safe). Shard: python extract9.py <kind> <i> <n>
processes dates[i::n]. Read-only remote parquet, column-projected,
coin-filtered at read.
"""
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, timedelta
from pathlib import Path

NS = Path(__file__).resolve().parents[1]          # network_study/
sys.path.insert(0, str(NS))

NEW9 = ["xyz:SMSN", "xyz:MSTR", "xyz:MRVL", "xyz:MRNA", "xyz:CBRS",
        "xyz:KIOXIA", "xyz:COIN", "xyz:LITE", "xyz:RKLB"]
START, END = "2026-07-18", "2026-11-17"           # warmup+analysis
OUT = Path(__file__).resolve().parent / "data" / "clean" / "hyperliquid"

import config  # noqa: E402
config.COINS = NEW9
config.DATA = OUT

import extract  # noqa: E402  (binds patched COINS/DATA at import)


def dates():
    a, b = date.fromisoformat(START), date.fromisoformat(END)
    while a <= b:
        yield a.isoformat()
        a += timedelta(days=1)


def run_kind(kind, shard_i=0, nshards=1, workers=6):
    fn = extract.PROCESSORS[kind]
    sub = OUT / kind
    t0 = time.time()
    done = skip = fail = 0
    todo = []
    for j, d in enumerate(dates()):
        if j % nshards != shard_i:
            continue
        expected = sub / f"{kind}_{d}.parquet"
        # fills files are named fills_<date>; candles/books same pattern
        if expected.exists() and expected.stat().st_size > 0:
            skip += 1
            continue
        todo.append(d)
    print(f"[{kind} shard{shard_i}/{nshards}] todo={len(todo)} "
          f"skip={skip}", flush=True)
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(fn, d): d for d in todo}
        for fu in as_completed(futs):
            d = futs[fu]
            try:
                msg = fu.result()
                done += 1
                if "EMPTY" in msg or "ERR" in msg:
                    fail += 1
                    print(f"  [{kind}] {msg}", flush=True)
            except Exception as e:
                fail += 1
                print(f"  [{kind}] {d} FAIL {type(e).__name__} "
                      f"{str(e)[:80]}", flush=True)
    print(f"[{kind} shard{shard_i}] done={done} fail={fail} "
          f"skip={skip} ({time.time()-t0:.0f}s)", flush=True)
    return fail


if __name__ == "__main__":
    kind = sys.argv[1] if len(sys.argv) > 1 else "fills"
    i = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    n = int(sys.argv[3]) if len(sys.argv) > 3 else 1
    w = int(sys.argv[4]) if len(sys.argv) > 4 else 6
    sys.exit(1 if run_kind(kind, i, n, w) else 0)
