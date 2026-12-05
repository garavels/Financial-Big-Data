"""Eligibility freeze for the archival holdout — coverage only, no labels.

Rule (protocol.md): name eligible iff
  (a) fills present on >=90% of test-window days (2026-10-12..11-17), AND
  (b) >=10 distinct train-window dates (2026-07-20..10-11) with >=100 fills.
Computes per-name per-day fill counts from extracted day files and writes
cohort_eligible.csv BEFORE any scoring. No substitution allowed.
"""
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
DATA = HERE / "data" / "clean" / "hyperliquid"
TEST_DAYS = pd.date_range("2026-10-12", "2026-11-17").strftime("%Y-%m-%d")
TRAIN_DAYS = pd.date_range("2026-07-20", "2026-10-11").strftime("%Y-%m-%d")
NEW9 = ["SMSN", "MSTR", "MRVL", "MRNA", "CBRS", "KIOXIA", "COIN", "LITE",
        "RKLB"]


def main():
    files = sorted((DATA / "fills").glob("fills_*.parquet"))
    rows = []
    for f in files:
        d = f.stem.replace("fills_", "")
        df = pd.read_parquet(f, columns=["coin"])
        vc = df.coin.value_counts()
        for coin, n in vc.items():
            rows.append({"date": d, "coin": coin, "n_fills": int(n)})
    cov = pd.DataFrame(rows)
    (HERE / "out").mkdir(exist_ok=True)
    cov.to_parquet(HERE / "out" / "fill_counts.parquet", index=False)

    res = []
    for name in NEW9:
        coin = f"xyz:{name}"
        sub = cov[cov.coin == coin]
        test_cov = sub[sub.date.isin(TEST_DAYS)]
        train_days = sub[(sub.date.isin(TRAIN_DAYS))
                         & (sub.n_fills >= 100)]
        n_test_days = test_cov.date.nunique()
        cov_frac = n_test_days / len(TEST_DAYS)
        ok = (cov_frac >= 0.90) and (train_days.date.nunique() >= 10)
        res.append({"name": name, "coin": coin,
                    "test_days_with_fills": int(n_test_days),
                    "test_coverage": round(cov_frac, 4),
                    "train_days_ge100": int(train_days.date.nunique()),
                    "median_test_fills_day":
                        float(test_cov.n_fills.median())
                        if len(test_cov) else 0.0,
                    "eligible": bool(ok)})
    df = pd.DataFrame(res)
    df.to_csv(HERE / "cohort_eligible.csv", index=False)
    print(df.to_string(index=False))
    print("ELIGIBLE:", ",".join(df.loc[df.eligible, "name"]))


if __name__ == "__main__":
    sys.exit(main())
