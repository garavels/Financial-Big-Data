"""Horizon robustness bench: XP vs XPU ridge at H=5/15/30/60 min.

Frozen per ../freeze.md. Reuses bench_holdout.py unchanged for frame
construction (usable-day mask -> HAR -> transform), ridge, and column
sets — only targets, masks, and horizons differ. Writes
preds_native.parquet, preds_matched.parquet, coverage_horizons.csv.
"""
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
AN = HERE.parent
sys.path.insert(0, str(AN))
import bench_holdout as B  # noqa: E402

FEAT = B.FEAT
OUT = HERE
HORIZONS = [5, 15, 30, 60]
LONGEST = max(HORIZONS)
TEST_START = B.TEST_START
ANALYSIS_START, ANALYSIS_END = B.ANALYSIS_START, B.ANALYSIS_END
SETS = B.SETS


def cov_ok_H(end_ns, cov_ns, H):
    """True iff every minute in [end, end+H] has book coverage.

    end_ns: int64 ns array of bin ends (5-min bin end = forecast
    origin). cov_ns: sorted int64 ns of book-covered minute starts.
    Need H+1 covered stamps (each fwd 1-min return needs its own and
    previous minute) -> count in [end, end+H] must equal H+1.
    """
    hi = end_ns + H * 60 * 1_000_000_000
    l = np.searchsorted(cov_ns, end_ns, side="left")
    r = np.searchsorted(cov_ns, hi, side="right")
    return (r - l) == (H + 1)


def run_name(name, usable_dates, cov_ns_by_coin, targets):
    tag = name.upper()
    coin = f"xyz:{name}"
    t0 = time.time()
    a = B.build_frame(tag, usable_dates)
    a = a.merge(targets[targets.name == name][
        ["bin"] + [f"rv_{h}m" for h in HORIZONS]],
        on="bin", how="left", validate="one_to_one")
    n = len(a)
    end_ns = (a.bin + pd.Timedelta(minutes=5)) \
        .values.astype("datetime64[ns]").astype(np.int64)
    is_test_origin = (a.bin >= TEST_START).values
    cov_ns = cov_ns_by_coin.get(coin)
    if cov_ns is None or len(cov_ns) == 0:
        print(f"{name}: NO book coverage -> skip", flush=True)
        return [], []

    mats = B.transform(a, sorted(set(sum(SETS.values(), []))))
    rows_native, rows_matched, covs = [], [], []

    valid = {}
    for h in HORIZONS:
        y = a[f"rv_{h}m"].values.astype(float)
        ok = cov_ok_H(end_ns, cov_ns, h) & np.isfinite(y)
        valid[h] = ok
        # native masks: horizon-specific purge bin_end+H <= test_start
        purge_ok = (end_ns + h * 60 * 1_000_000_000
                    <= TEST_START.value)
        tr = purge_ok & ok
        te = is_test_origin & ok
        covs.append({"name": name, "horizon": h, "sample": "native",
                     "n": n, "n_train": int(tr.sum()),
                     "n_test": int(te.sum()),
                     "train_last": str(a.bin.values[
                         np.where(tr)[0][-1]]) if tr.any() else None,
                     "test_last": str(a.bin.values[
                         np.where(te)[0][-1]]) if te.any() else None})
        for sname, cols in SETS.items():
            Xall = mats[cols].values.astype(float)
            tr_idx, te_idx = np.where(tr)[0], np.where(te)[0]
            if len(tr_idx) == 0 or len(te_idx) == 0:
                continue
            ptr = B.ridge_pred(Xall[tr_idx], y[tr_idx],
                               Xall[te_idx])
            rows_native.append(pd.DataFrame({
                "name": name, "set": sname, "horizon": h,
                "sample": "native",
                "bin": a.bin.values[te_idx],
                "date": a.date.values[te_idx],
                "y": y[te_idx], "pred": ptr}))

    # matched: strictest (60m) purge + valid for EVERY horizon
    purge_m = (end_ns + LONGEST * 60 * 1_000_000_000
               <= TEST_START.value)
    allvalid = np.logical_and.reduce([valid[h] for h in HORIZONS])
    tr_m = purge_m & allvalid
    te_m = is_test_origin & allvalid
    covs.append({"name": name, "horizon": "matched",
                 "sample": "matched", "n": n,
                 "n_train": int(tr_m.sum()), "n_test": int(te_m.sum()),
                 "train_last": str(a.bin.values[
                     np.where(tr_m)[0][-1]]) if tr_m.any() else None,
                 "test_last": str(a.bin.values[
                     np.where(te_m)[0][-1]]) if te_m.any() else None})
    for h in HORIZONS:
        y = a[f"rv_{h}m"].values.astype(float)
        for sname, cols in SETS.items():
            Xall = mats[cols].values.astype(float)
            tr_idx, te_idx = np.where(tr_m)[0], np.where(te_m)[0]
            if len(tr_idx) == 0 or len(te_idx) == 0:
                continue
            ptr = B.ridge_pred(Xall[tr_idx], y[tr_idx],
                               Xall[te_idx])
            rows_matched.append(pd.DataFrame({
                "name": name, "set": sname, "horizon": h,
                "sample": "matched",
                "bin": a.bin.values[te_idx],
                "date": a.date.values[te_idx],
                "y": y[te_idx], "pred": ptr}))
    print(f"{name}: done ({time.time()-t0:.0f}s)", flush=True)
    return rows_native, rows_matched, covs


def main():
    elig = pd.read_csv(AN / "cohort_eligible.csv")
    names = elig.loc[elig.eligible, "name"].tolist()
    print("eligible:", names, flush=True)
    ud = pd.read_csv(AN / "usable_days.csv")
    usable = {nm: set(g.date) for nm, g in ud.groupby("name")}
    bm = pd.read_parquet(AN / "book_minutes.parquet")
    bm["minute"] = pd.to_datetime(bm.minute, utc=True)
    cov_ns_by_coin = {}
    for coin, g in bm.groupby("coin"):
        v = np.sort(g.minute.values.astype("datetime64[ns]")
                    .astype(np.int64))
        cov_ns_by_coin[coin] = v
    targets = pd.read_parquet(OUT / "targets_horizons.parquet")
    targets["bin"] = pd.to_datetime(targets.bin, utc=True)

    rn, rm, covs = [], [], []
    for nm in names:
        udates = usable.get(nm, set())
        n_r, m_r, c_r = run_name(nm, udates, cov_ns_by_coin, targets)
        rn += n_r
        rm += m_r
        covs += c_r
    pd.concat(rn, ignore_index=True).to_parquet(
        OUT / "preds_native.parquet", index=False)
    pd.concat(rm, ignore_index=True).to_parquet(
        OUT / "preds_matched.parquet", index=False)
    pd.DataFrame(covs).to_csv(OUT / "coverage_horizons.csv",
                              index=False)
    print(f"native rows={sum(len(x) for x in rn)} "
          f"matched rows={sum(len(x) for x in rm)}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
