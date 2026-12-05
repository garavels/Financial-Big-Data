"""Coverage audit + usable-day freeze (coverage only, no labels).

Per coin x UTC date: fill rows, book rows, candle rows from extracted
day files. Defines:
  usable_day(coin,date) = fills>0 AND books>0 AND candles>0
    (a day with any stream missing is excluded entirely — no silent
    zero-filling of market data)
  eligible(name)      = protocol rule: >=90% of test days usable AND
    >=10 train dates with >=100 fills (fills proxy kept from protocol;
    book/candle presence enforced via usable_day on top)
Writes coverage_audit.csv, usable_days.csv, cohort_eligible.csv.
"""
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
DATA = HERE / "data" / "clean" / "hyperliquid"
TEST_DAYS = set(pd.date_range("2026-10-12", "2026-11-17")
                .strftime("%Y-%m-%d"))
TRAIN_DAYS = set(pd.date_range("2026-07-20", "2026-10-11")
                 .strftime("%Y-%m-%d"))
NEW9 = ["SMSN", "MSTR", "MRVL", "MRNA", "CBRS", "KIOXIA", "COIN", "LITE",
        "RKLB"]


def day_counts(kind, col="coin"):
    """date x coin -> row count for one stream."""
    rows = []
    for f in sorted((DATA / kind).glob("*.parquet")):
        d = f.stem.replace(f"{kind}_", "")
        df = pd.read_parquet(f, columns=[col])
        vc = df[col].value_counts()
        for coin, n in vc.items():
            rows.append({"date": d, "coin": coin, "n": int(n)})
    return pd.DataFrame(rows)


def main():
    fills = day_counts("fills").rename(columns={"n": "n_fills"})
    books = day_counts("books").rename(columns={"n": "n_books"})
    candles = day_counts("candles").rename(columns={"n": "n_candles"})
    cov = fills.merge(books, on=["date", "coin"], how="outer") \
             .merge(candles, on=["date", "coin"], how="outer") \
             .fillna(0)
    cov["usable"] = (cov.n_fills > 0) & (cov.n_books > 0) & \
                    (cov.n_candles > 0)
    cov.to_csv(HERE / "coverage_audit.csv", index=False)

    ud = cov[cov.usable][["date", "coin"]].copy()
    ud["name"] = ud.coin.str.replace("xyz:", "", regex=False)
    ud.to_csv(HERE / "usable_days.csv", index=False)

    res = []
    for name in NEW9:
        coin = f"xyz:{name}"
        sub = cov[cov.coin == coin]
        test_sub = sub[sub.date.isin(TEST_DAYS)]
        n_test_usable = int(test_sub.usable.sum())
        test_cov = n_test_usable / len(TEST_DAYS)
        train_ok = sub[(sub.date.isin(TRAIN_DAYS))
                       & (sub.usable) & (sub.n_fills >= 100)]
        n_train = train_ok.date.nunique()
        # protocol rule: >=90% test coverage AND >=10 train days >=100 fills
        ok = (test_cov >= 0.90) and (n_train >= 10)
        res.append({"name": name, "coin": coin,
                    "test_days_usable": n_test_usable,
                    "test_coverage": round(test_cov, 4),
                    "train_days_usable_ge100": n_train,
                    "median_test_fills":
                        float(test_sub.n_fills.median()),
                    "median_test_books":
                        float(test_sub.n_books.median()),
                    "eligible": bool(ok)})
    df = pd.DataFrame(res)
    df.to_csv(HERE / "cohort_eligible.csv", index=False)
    print(df.to_string(index=False))
    print("ELIGIBLE:", ",".join(df.loc[df.eligible, "name"]))


if __name__ == "__main__":
    sys.exit(main())
