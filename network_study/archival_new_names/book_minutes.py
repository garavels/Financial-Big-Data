"""Per-coin book-minute coverage: distinct minutes with >=1 snapshot.

Used to verify forward-target windows are fully covered (a book gap
inside (bin_end, bin_end+15m] would silently zero-fill via ffill).
Reads only (time, coin) columns; caches to book_minutes.parquet.
"""
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
DATA = HERE / "data" / "clean" / "hyperliquid"
OUT = HERE / "book_minutes.parquet"
NEW9 = [f"xyz:{n}" for n in
        ["SMSN", "MSTR", "MRVL", "MRNA", "CBRS", "KIOXIA", "COIN",
         "LITE", "RKLB"]]


def main():
    if OUT.exists():
        print("exists -> skip", flush=True)
        return 0
    frames = []
    files = sorted((DATA / "books").glob("*.parquet"))
    for i, f in enumerate(files):
        df = pd.read_parquet(f, columns=["time", "coin"])
        df["minute"] = df.time.dt.floor("min")
        frames.append(df[["coin", "minute"]].drop_duplicates())
        if (i + 1) % 20 == 0:
            print(f"{i+1}/{len(files)}", flush=True)
    cov = pd.concat(frames).drop_duplicates().reset_index(drop=True)
    cov = cov[cov.coin.isin(NEW9)]
    cov.to_parquet(OUT, index=False)
    print(f"wrote {OUT} rows={len(cov)}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
