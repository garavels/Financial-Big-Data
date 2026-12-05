"""Coverage audit for orig-17 Jul18-Nov17 (root reservoir data).

Coverage only — no labels. usable_day = fills>0 & books>0 & candles>0
(same rule as source panels; >=90% book-minute rule was June-test-only
in the early replication and is not applied here — per-bin cov_ok in
scoring enforces book coverage identically across panels).
Writes coverage_orig.csv + usable_days_orig.csv (all 17 names).
"""
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
DATA = ROOT / "data" / "clean" / "hyperliquid"
sys.path.insert(0, str(HERE.parent))
from config import COINS, COIN_TAG  # noqa: E402


def day_counts(kind):
    rows = []
    for f in sorted((DATA / kind).glob("*.parquet")):
        d = f.stem.replace(f"{kind}_", "")
        df = pd.read_parquet(f, columns=["coin"])
        for coin, n in df.coin.value_counts().items():
            rows.append({"date": d, "coin": coin, "n": int(n)})
    return pd.DataFrame(rows)


def book_minute_frac():
    bm = pd.read_parquet(HERE / "book_minutes_orig.parquet")
    bm["date"] = bm.minute.dt.strftime("%Y-%m-%d")
    cnt = bm.groupby(["date", "coin"]).size().rename("cov_min") \
        .reset_index()
    cnt["frac"] = cnt.cov_min / 1440.0
    return cnt


def main():
    fills = day_counts("fills").rename(columns={"n": "n_fills"})
    books = day_counts("books").rename(columns={"n": "n_books"})
    candles = day_counts("candles").rename(columns={"n": "n_candles"})
    cov = fills.merge(books, on=["date", "coin"], how="outer") \
             .merge(candles, on=["date", "coin"], how="outer") \
             .fillna(0)
    frac = book_minute_frac()
    cov = cov.merge(frac[["date", "coin", "frac"]],
                    on=["date", "coin"], how="left")
    cov["frac"] = cov.frac.fillna(0.0)
    cov["usable"] = (cov.n_fills > 0) & (cov.n_books > 0) & \
                    (cov.n_candles > 0)
    cov.to_csv(HERE / "coverage_orig.csv", index=False)

    ud = cov[cov.usable][["date", "coin"]].copy()
    ud["name"] = ud.coin.str.replace("xyz:", "", regex=False)
    ud = ud[ud.name.isin(COIN_TAG.values())]
    ud.to_csv(HERE / "usable_days_orig.csv", index=False)
    print(ud.groupby("name").size().to_string())
    return 0


if __name__ == "__main__":
    sys.exit(main())
