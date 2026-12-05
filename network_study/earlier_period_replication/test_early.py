"""Unit checks for early-period masks (run: python test_early.py)."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import bench_early as B  # noqa: E402


def main():
    # --- cov_ok_bins: 16 consecutive covered minutes required ---
    base = pd.Timestamp("2026-06-01 00:00", tz="UTC")
    # covered minutes: every minute in [00:00, 02:00) EXCEPT 00:30-00:31
    cov = []
    t = base
    while t < base + pd.Timedelta(hours=2):
        if not (base + pd.Timedelta(minutes=30)
                <= t < base + pd.Timedelta(minutes=31)):
            cov.append(t)
        t += pd.Timedelta(minutes=1)
    cov_ns = np.array([x.value for x in cov], dtype=np.int64)
    # bin ending 00:25 -> window minutes 00:25..00:40 -> includes
    # missing 00:30 -> False
    e1 = np.array([(base + pd.Timedelta(minutes=25)).value],
                  dtype=np.int64)
    assert not B.cov_ok_bins(e1, cov_ns)[0]
    # bin ending 00:10 -> window 00:10..00:25 -> all covered -> True
    e2 = np.array([(base + pd.Timedelta(minutes=10)).value],
                  dtype=np.int64)
    assert B.cov_ok_bins(e2, cov_ns)[0]
    # bin ending 00:45 -> window 00:45..01:00 -> all covered -> True
    e3 = np.array([(base + pd.Timedelta(minutes=45)).value],
                  dtype=np.int64)
    assert B.cov_ok_bins(e3, cov_ns)[0]
    # bin ending 01:50 -> window ..02:05 exceeds coverage -> False
    e4 = np.array([(base + pd.Timedelta(minutes=110)).value],
                  dtype=np.int64)
    assert not B.cov_ok_bins(e4, cov_ns)[0]

    # --- purge boundary: last train bin_end+15m <= Jun1 00:00 ---
    TEST = B.TEST_START.value
    last_ok_bin = pd.Timestamp("2026-05-31 23:40", tz="UTC")
    end_ns = np.array([(last_ok_bin + pd.Timedelta(minutes=5)).value],
                      dtype=np.int64)
    assert end_ns[0] + 15 * 60 * 1_000_000_000 <= TEST
    too_late = pd.Timestamp("2026-05-31 23:45", tz="UTC")
    end_ns2 = np.array([(too_late + pd.Timedelta(minutes=5)).value],
                       dtype=np.int64)
    assert end_ns2[0] + 15 * 60 * 1_000_000_000 > TEST
    print("ALL EARLY MASK CHECKS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
