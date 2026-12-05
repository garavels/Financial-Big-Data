"""Book-minute coverage for orig-17 Jul18-Nov17 (root reservoir data).

Same construction as earlier_period_replication/book_minutes_early.py.
"""
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
DATA = ROOT / "data" / "clean" / "hyperliquid"
OUT = HERE / "book_minutes_orig.parquet"
sys.path.insert(0, str(HERE.parent))
from config import COINS  # noqa: E402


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
        if (i + 1) % 25 == 0:
            print(f"{i+1}/{len(files)}", flush=True)
    cov = pd.concat(frames).drop_duplicates().reset_index(drop=True)
    cov = cov[cov.coin.isin(COINS)]
    cov.to_parquet(OUT, index=False)
    print(f"wrote {OUT} rows={len(cov)}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
