"""Coverage audit + eligibility freeze for the early period.

Coverage only — NO labels/scoring. Per coin x UTC date row counts for
fills/books/candles + book-minute coverage fraction. Freezes:
  usable_day      = fills>0 & books>0 & candles>0
  june_usable_day = usable_day & book-minute coverage >= 90% of day
  eligible(name)  = >=20 May days with >=100 fills & usable books
                    AND >=27/30 June days june_usable
  common_test_dates = dates june_usable for EVERY eligible name
Writes coverage_early.csv, usable_days_early.csv,
cohort_eligible_early.csv, common_dates.csv.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
DATA = HERE / "data" / "clean" / "hyperliquid"
sys.path.insert(0, str(HERE.parent))
from config import COINS, COIN_TAG  # noqa: E402

MAY_DAYS = set(pd.date_range("2026-05-01", "2026-05-31")
               .strftime("%Y-%m-%d"))
JUNE_DAYS = set(pd.date_range("2026-06-01", "2026-06-30")
                .strftime("%Y-%m-%d"))


def day_counts(kind):
    rows = []
    for f in sorted((DATA / kind).glob("*.parquet")):
        d = f.stem.replace(f"{kind}_", "")
        df = pd.read_parquet(f, columns=["coin"])
        for coin, n in df.coin.value_counts().items():
            rows.append({"date": d, "coin": coin, "n": int(n)})
    return pd.DataFrame(rows)


def book_minute_frac():
    """date x coin -> fraction of day's minutes with >=1 book."""
    bm = pd.read_parquet(HERE / "book_minutes_early.parquet")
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
    cov["june_usable"] = cov.usable & (cov.frac >= 0.90)
    cov["period"] = np.where(cov.date.isin(MAY_DAYS), "may",
                    np.where(cov.date.isin(JUNE_DAYS), "june", "other"))
    cov.to_csv(HERE / "coverage_early.csv", index=False)

    res = []
    for coin in COINS:
        name = COIN_TAG[coin]
        sub = cov[cov.coin == coin]
        may = sub[sub.date.isin(MAY_DAYS)]
        jun = sub[sub.date.isin(JUNE_DAYS)]
        may_ok = may[(may.n_fills >= 100) & may.usable]
        n_may = may_ok.date.nunique()
        n_jun = int(jun.june_usable.sum())
        med_may_fills = float(may.n_fills.median())
        ok = (n_may >= 20) and (n_jun >= 27)
        res.append({"name": name, "coin": coin,
                    "may_days_ge100_usable": int(n_may),
                    "june_days_usable": n_jun,
                    "median_may_fills": med_may_fills,
                    "first_fill_date":
                        str(sub.loc[sub.n_fills > 0, "date"].min()),
                    "eligible": bool(ok)})
    elig = pd.DataFrame(res)
    elig.to_csv(HERE / "cohort_eligible_early.csv", index=False)
    print(elig.to_string(index=False))

    names = elig.loc[elig.eligible, "name"].tolist()
    ud = cov[cov.usable & cov.coin.isin(
        [f"xyz:{n}" for n in names])][["date", "coin"]].copy()
    ud["name"] = ud.coin.str.replace("xyz:", "", regex=False)
    ud.to_csv(HERE / "usable_days_early.csv", index=False)

    if names:
        jun = cov[cov.coin.isin([f"xyz:{n}" for n in names])
                  & cov.date.isin(JUNE_DAYS) & cov.june_usable].copy()
        jun["name"] = jun.coin.str.replace("xyz:", "", regex=False)
        common = sorted(set.intersection(
            *[set(g.date) for _, g in jun.groupby("name")])) \
            if names else []
    else:
        common = []
    pd.DataFrame({"date": common}).to_csv(
        HERE / "common_dates.csv", index=False)
    print(f"\nELIGIBLE: {names}")
    print(f"common june test dates: {len(common)} -> {common[:3]}..."
          f"{common[-3:] if common else ''}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
