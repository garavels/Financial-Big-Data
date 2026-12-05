"""Build fwd_rv targets at H=5/15/30/60 min for the 9 names.

Replicates features.targets() exactly (see test_targets.py) on the
same ffill'd 1-min mid series and same invalid-quote filter as
build_features.py. Writes targets_horizons.parquet
(name, bin, rv_5m, rv_15m, rv_30m, rv_60m) + targets_parity.csv
(regenerated 15m vs stored fwd_rv_15m column).
"""
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent          # horizon_robustness/
AN = HERE.parent                                # archival_new_names/
NS = AN.parent                                  # network_study/
DATA = AN / "data" / "clean" / "hyperliquid"
FEAT = DATA / "features"
OUT = HERE / "targets_horizons.parquet"
HORIZONS = [5, 15, 30, 60]
NEW9 = ["SMSN", "MSTR", "MRVL", "MRNA", "CBRS", "KIOXIA", "COIN",
        "LITE", "RKLB"]

sys.path.insert(0, str(NS))
sys.path.insert(0, str(HERE))
import features as F  # noqa: E402
from test_targets import targets_H  # noqa: E402


def load_col(source, coin):
    dfs = [pd.read_parquet(f, filters=[("coin", "==", coin)])
           for f in sorted((DATA / source).glob("*.parquet"))]
    return pd.concat(dfs, ignore_index=True)


def targets_for_coin(name):
    tag = name.upper()
    coin = f"xyz:{name}"
    books = load_col("books", coin).sort_values(
        "time", kind="mergesort").reset_index(drop=True)
    books = books[(books.bid_px > 0) & (books.ask_px > 0)
                  & books.bid_px.notna() & books.ask_px.notna()]
    feat = pd.read_parquet(FEAT / f"features_{tag}.parquet",
                           columns=["bin", "fwd_rv_15m"])
    grid = pd.DatetimeIndex(
        list(feat.bin) + [feat.bin.iloc[-1] + pd.Timedelta(minutes=5)])
    # sanity: uniform 5-min grid
    assert (grid[1:] - grid[:-1] == pd.Timedelta(minutes=5)).all()
    mid1m = F.mid_price_series(books.reset_index(drop=True))
    rows = {"name": name, "bin": feat.bin.values}
    for h in HORIZONS:
        rows[f"rv_{h}m"] = targets_H(mid1m, grid, h)
    tdf = pd.DataFrame(rows)
    # parity: regenerated 15m vs stored column on identical bins
    d = np.abs(tdf.rv_15m.values - feat.fwd_rv_15m.values.astype(float))
    both_nan = np.isnan(tdf.rv_15m.values) & \
        np.isnan(feat.fwd_rv_15m.values.astype(float))
    d[both_nan] = 0.0
    return tdf, {"name": name, "max_abs_diff": float(np.nanmax(d)),
                 "n_both_nan": int(both_nan.sum()),
                 "n_rows": len(tdf)}


def main():
    if OUT.exists():
        print("targets_horizons.parquet exists -> skip", flush=True)
        return 0
    all_t, parity = [], []
    for nm in NEW9:
        t0 = time.time()
        tdf, par = targets_for_coin(nm)
        all_t.append(tdf)
        parity.append(par)
        print(f"{nm}: {len(tdf)} bins ({time.time()-t0:.0f}s) "
              f"parity max|d|={par['max_abs_diff']:.3e}", flush=True)
    pd.concat(all_t, ignore_index=True).to_parquet(OUT, index=False)
    pd.DataFrame(parity).to_csv(HERE / "targets_parity.csv",
                                index=False)
    print(f"wrote {OUT}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
