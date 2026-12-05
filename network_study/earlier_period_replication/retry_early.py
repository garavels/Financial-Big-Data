"""Retry day-files missing after the main extraction pass.

For each kind, finds expected dates without a nonempty parquet and
re-runs extract_early.run_kind (which skips existing). Bounded: max 2
rounds, 4 parallel day-jobs via the extractor's own thread pool is
already inside run_kind — here we just call run_kind once per kind
per round (it re-enumerates missing dates). Wall-clock guard: stop
starting new rounds after SOFT_DEADLINE_S seconds since script start.
"""
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import extract_early as E  # noqa: E402

OUT = E.OUT
SOFT_DEADLINE_S = 45 * 60      # leave room for downstream pipeline
MAX_ROUNDS = 2


def missing(kind):
    sub = OUT / kind
    miss = []
    for d in E.dates_for(kind):
        p = sub / f"{kind}_{d}.parquet"
        if not (p.exists() and p.stat().st_size > 0):
            miss.append(d)
    return miss


def main():
    t0 = time.time()
    for rnd in range(1, MAX_ROUNDS + 1):
        todo_kinds = [k for k in ("fills", "books", "candles")
                      if missing(k)]
        if not todo_kinds:
            print("all kinds complete", flush=True)
            break
        print(f"round {rnd}: missing " +
              ", ".join(f"{k}={len(missing(k))}" for k in todo_kinds),
              flush=True)
        if time.time() - t0 > SOFT_DEADLINE_S:
            print("soft deadline -> stop retrying", flush=True)
            break
        for k in todo_kinds:
            if time.time() - t0 > SOFT_DEADLINE_S:
                break
            print(f"retry {k} ({len(missing(k))} missing)",
                  flush=True)
            try:
                E.run_kind(k, 0, 1, workers=6)
            except Exception as e:
                print(f"retry {k} FAIL {e}", flush=True)
    for k in ("fills", "books", "candles"):
        m = missing(k)
        print(f"FINAL {k}: missing {len(m)} -> {m}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
