"""Unit checks for targets_H endpoint convention (run: python test_targets.py).

Convention (identical to features.targets): fwd_rv_H at bin with end E
sums squared 1-min mid log-returns timestamped in (E, E+H] minutes.
Return at minute m = log(mid[m]/mid[m-1]) is stamped at m.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
NS = HERE.parent.parent
sys.path.insert(0, str(NS))
import features as F  # noqa: E402


def targets_H(mid1m: pd.Series, grid, H_min: int):
    """features.targets() generalized: window (end, end+H_min]."""
    n = len(grid) - 1
    ends = grid[1:]
    end_ns = ends.values.astype("datetime64[ns]").astype(np.int64)
    idx_ns = mid1m.index.values.astype("datetime64[ns]").astype(np.int64)
    r1 = np.log(mid1m.values[1:] / mid1m.values[:-1])
    r1_ns = idx_ns[1:]
    cum = np.concatenate([[0.0], np.cumsum(r1 ** 2)])
    j0 = np.searchsorted(r1_ns, end_ns, side="right")
    j1 = np.searchsorted(r1_ns,
                         end_ns + H_min * 60 * 1_000_000_000,
                         side="right")
    j1 = np.minimum(j1, len(r1))
    rv = cum[j1] - cum[j0]
    return np.sqrt(np.maximum(rv, 0.0))


def main():
    # mid1m: minutes 0..9 UTC, mid = 100*(1.001**m) -> r1[m]=log(1.001)
    idx = pd.date_range("2026-01-01", periods=10, freq="min", tz="UTC")
    mid = pd.Series(100.0 * (1.001 ** np.arange(10)), index=idx)
    # bins: [−5m,0m),[0,5),[5,10),[10,15) -> ends at 0,5,10,15
    grid = pd.DatetimeIndex(["2025-12-31 23:55", "2026-01-01 00:00",
                             "2026-01-01 00:05", "2026-01-01 00:10",
                             "2026-01-01 00:15"], tz="UTC")
    r = np.log(1.001)
    # returns are stamped at minutes 1..9. For H=4:
    #   bin0 end=00:00 -> stamps 00:01..00:04 -> 4 returns
    #   bin1 end=00:05 -> stamps 00:06..00:09 -> 4 returns
    #   bin2 end=00:10 -> stamps 00:11..00:14 -> none exist -> 0
    #   bin3 end=00:15 -> stamps 00:16..00:19 -> none exist -> 0
    got = targets_H(mid, grid, 4)
    exp = np.array([np.sqrt(4) * r, np.sqrt(4) * r, 0.0, 0.0])
    assert np.allclose(got, exp, atol=1e-12), (got, exp)

    # endpoint inclusivity: H=1 at end=00:05 -> window (00:05,00:06]
    #   -> only stamp 00:06 -> rv=|r|
    got1 = targets_H(mid, grid[1:3], 1)   # ends 00:05,00:10
    assert np.isclose(got1[0], r, atol=1e-12), got1
    # H=0 degenerate -> window empty -> 0
    got0 = targets_H(mid, grid[1:3], 0)
    assert np.all(got0 == 0.0), got0

    # parity with features.targets at H=15 on same series (extended)
    idx15 = pd.date_range("2026-01-01", periods=40, freq="min", tz="UTC")
    mid15 = pd.Series(100.0 * (1.0005 ** np.arange(40)), index=idx15)
    g15 = pd.DatetimeIndex(["2025-12-31 23:55"] +
                           [f"2026-01-01 00:{m:02d}" for m in
                            range(0, 40, 5)] +
                           ["2026-01-01 00:40"], tz="UTC")
    mine = targets_H(mid15, g15, 15)
    ref = F.targets(mid15, g15)
    assert np.allclose(mine, ref.fwd_rv_15m.values, atol=1e-15), \
        np.abs(mine - ref.fwd_rv_15m.values).max()
    print("ALL UNIT CHECKS PASSED")
    print("H=4 example:", got)
    print("H=15 parity max|diff|:",
          float(np.abs(mine - ref.fwd_rv_15m.values).max()))


if __name__ == "__main__":
    sys.exit(main())
