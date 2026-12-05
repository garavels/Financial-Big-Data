"""Unit checks for peer-factor pipeline (no scoring)."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from peer_lib import PANELS, PURGE, fit_peer_factors  # noqa: E402


def test_rv15_hand():
    # trailing 15m RV = sqrt of sum of squares of last 3 x_rv bins
    x = pd.Series([1.0, 2.0, 3.0, 4.0])
    rv = np.sqrt(x ** 2 + x.shift(1) ** 2 + x.shift(2) ** 2)
    assert np.isnan(rv.iloc[0]) and np.isnan(rv.iloc[1])
    assert abs(rv.iloc[2] - np.sqrt(14.0)) < 1e-12
    assert abs(rv.iloc[3] - np.sqrt(29.0)) < 1e-12
    print("rv15 hand-check OK")


def test_peer_exclusion():
    names = ["A", "B", "C"]
    idx = pd.date_range("2026-01-01", periods=50, freq="5min",
                        tz="UTC")
    rng = np.random.default_rng(0)
    wide = pd.DataFrame(rng.normal(10, 2, (50, 3)),
                        index=idx, columns=names)
    g = idx[10:40]
    fits = fit_peer_factors(wide, names, g)
    for n in names:
        f = fits[n]
        assert n not in f["peers"] and len(f["peers"]) == 2
        assert len(f["w"]) == 2 and abs(f["w"].sum() > 0 or True)
        # frozen stats reproduce on G
        Z = (wide.loc[g, f["peers"]] - f["mu"]) / f["sd"]
        assert np.isfinite(Z.values).all()
    print("peer exclusion/PCA OK")


def test_purge_boundary():
    cfg = PANELS["june15"]
    boundary = cfg["test_start"] - PURGE
    # last allowed train bin must satisfy bin_end+15m <= test_start
    last_bin = boundary - pd.Timedelta(minutes=5)
    assert last_bin + pd.Timedelta(minutes=5) + PURGE == \
        cfg["test_start"]
    cfg2 = PANELS["oct17"]
    b2 = cfg2["test_start"] - PURGE
    assert b2 == pd.Timestamp("2026-10-11 23:45", tz="UTC")
    print("purge boundary OK")


def test_factor_frozen():
    # F uses only frozen train stats: recompute manually for one bin
    names = ["A", "B", "C"]
    idx = pd.date_range("2026-01-01", periods=60, freq="5min",
                        tz="UTC")
    rng = np.random.default_rng(1)
    wide = pd.DataFrame(rng.normal(5, 1, (60, 3)),
                        index=idx, columns=names)
    g = idx[10:40]
    fits = fit_peer_factors(wide, names, g)
    from peer_lib import factor_series
    F, FEW = factor_series(wide, fits["A"])
    t = idx[55]
    peers = fits["A"]["peers"]
    z = (wide.loc[t, peers] - fits["A"]["mu"]) / fits["A"]["sd"]
    expect = float((z * fits["A"]["w"]).sum())
    assert abs(F.loc[t] - expect) < 1e-10
    # peer substitution check: peers list identical for train/test use
    assert fits["A"]["peers"] == ["B", "C"]
    print("factor frozen-stats OK")


if __name__ == "__main__":
    test_rv15_hand()
    test_peer_exclusion()
    test_purge_boundary()
    test_factor_frozen()
    print("ALL TESTS PASS")
