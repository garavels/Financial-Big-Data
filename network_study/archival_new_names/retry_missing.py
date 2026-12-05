"""Retry only the timed-out archive files (<=2 attempts, 4 parallel,
20-min cap per attempt). Subprocess `timeout` enforces the cap; a
backstop subprocess timeout kills stragglers. Resume-safe: existing
nonempty outputs are skipped."""
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

HERE = Path(__file__).resolve().parent
PY = HERE.parents[1] / ".venv" / "bin" / "python"
DATA = HERE / "data" / "clean" / "hyperliquid"
CAP = 1200          # seconds per attempt
MAX_ATT = 2
WORKERS = 4

MISSING = [("fills", "2026-11-17"),
           ("books", "2026-09-02"), ("books", "2026-09-03"),
           ("books", "2026-09-06"), ("books", "2026-10-08"),
           ("books", "2026-10-09"), ("books", "2026-10-13"),
           ("books", "2026-10-14")]

CODE = (
    "import sys; sys.path.insert(0,'.'); import extract9;"
    "print(extract9.extract.PROCESSORS[sys.argv[1]](sys.argv[2]),"
    " flush=True)"
)


def exists(kind, d):
    p = DATA / kind / f"{kind}_{d}.parquet"
    return p.exists() and p.stat().st_size > 0


def attempt(kind, d):
    cmd = ["timeout", str(CAP), str(PY), "-c", CODE, kind, d]
    try:
        r = subprocess.run(cmd, cwd=HERE, capture_output=True,
                           text=True, timeout=CAP + 60)
        return r.returncode, (r.stdout or "")[-200:] + \
            (r.stderr or "")[-200:]
    except subprocess.TimeoutExpired:
        return -9, "backstop timeout"


def job(kind, d):
    if exists(kind, d):
        return f"SKIP {kind} {d}"
    for att in range(1, MAX_ATT + 1):
        t0 = time.time()
        rc, tail = attempt(kind, d)
        ok = exists(kind, d)
        print(f"att{att} {kind} {d} rc={rc} ok={ok} "
              f"({time.time()-t0:.0f}s) {tail.strip()[:120]}",
              flush=True)
        if ok:
            return f"OK {kind} {d}"
    return f"STILL_MISSING {kind} {d}"


def main():
    results = []
    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        futs = {ex.submit(job, k, d): (k, d) for k, d in MISSING}
        for fu in as_completed(futs):
            results.append(fu.result())
    print("\n".join(sorted(results)))
    still = [r for r in results if r.startswith("STILL_MISSING")]
    for k in ("fills", "candles", "books"):
        n = len(list((DATA / k).glob("*.parquet")))
        print(f"{k}: {n} files")
    return 1 if still else 0


if __name__ == "__main__":
    sys.exit(main())
