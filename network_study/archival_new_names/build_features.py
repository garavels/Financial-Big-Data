"""Build XP/XPU feature frames for the 9 archival names.

Identical construction to network_study/features.py run_coin() MINUS the
network (Z) pass — topology is excluded by design. Reuses the frozen
functions; only the I/O paths differ (archival_new_names/data).
"""
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
NS = HERE.parent
sys.path.insert(0, str(NS))
DATA = HERE / "data" / "clean" / "hyperliquid"

import config  # noqa: E402
config.DATA = DATA                     # patch before features import
import features as F  # noqa: E402
import pandas as pd  # noqa: E402
import numpy as np  # noqa: E402

NEW9 = ["xyz:SMSN", "xyz:MSTR", "xyz:MRVL", "xyz:MRNA", "xyz:CBRS",
        "xyz:KIOXIA", "xyz:COIN", "xyz:LITE", "xyz:RKLB"]
FEAT = DATA / "features"
FEAT.mkdir(parents=True, exist_ok=True)


def load_col(source, coin):
    dfs = [pd.read_parquet(f, filters=[("coin", "==", coin)])
           for f in sorted((DATA / source).glob("*.parquet"))]
    return pd.concat(dfs, ignore_index=True)


def run_coin(coin):
    tag = coin.split(":", 1)[1]
    out = FEAT / f"features_{tag}.parquet"
    if out.exists():
        print(f"skip {tag} (exists)", flush=True)
        return
    t0 = time.time()
    fills = load_col("fills", coin).sort_values(
        "timestamp", kind="mergesort").reset_index(drop=True)
    books = load_col("books", coin).sort_values(
        "time", kind="mergesort").reset_index(drop=True)
    # hygiene: reservoir book rows can have empty bid/ask arrays ->
    # NaN px; a leading NaN mid makes the whole cumsum-RV series NaN
    # (hit MRNA 2026-08-19 13:42). Drop non-finite/non-positive quotes.
    books = books[(books.bid_px > 0) & (books.ask_px > 0)
                  & books.bid_px.notna() & books.ask_px.notna()] \
        .reset_index(drop=True)
    print(f"{tag}: fills {len(fills)} books {len(books)} "
          f"({time.time()-t0:.0f}s)", flush=True)
    if len(fills) == 0 or len(books) == 0:
        print(f"{tag}: EMPTY -> skip", flush=True)
        return

    ts_all = pd.concat([fills.timestamp, books.time])
    grid = F.bin_grid(ts_all.min(), ts_all.max())
    trades = F.build_trades(fills, coin)
    xu = F.agg_xu(fills, trades, grid)
    bf = F.book_features(books, grid)
    df = xu.merge(bf, on="bin", how="left")
    mid_last = df["mid_last"].ffill()
    df["x_ret"] = np.log(mid_last / mid_last.shift(1))
    df.loc[df.x_ret.abs() > 0.5, "x_ret"] = np.nan
    df["x_ret"] = df["x_ret"].fillna(0.0)
    df["x_ret_lag1"] = df["x_ret"].shift(1).fillna(0.0)
    df = df.drop(columns=["mid_last"])

    mid1m = F.mid_price_series(books)
    df["x_rv"] = F.rv_bins(mid1m, grid)
    df["x_rv_lag1"] = df["x_rv"].shift(1)
    tgt = F.targets(mid1m, grid)
    df = df.merge(tgt, on="bin", how="left")

    df["coin"] = coin
    df["date"] = df["bin"].dt.date.astype(str)
    df.to_parquet(out, index=False)
    print(f"{tag}: wrote {out.name} rows={len(df)} "
          f"({time.time()-t0:.0f}s)", flush=True)


if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    coins = NEW9 if which == "all" else \
        [f"xyz:{c.strip().upper()}" for c in which.split(",")]
    for c in coins:
        run_coin(c)
