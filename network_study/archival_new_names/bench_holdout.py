"""Locked holdout scoring: XP vs XPU ridge on the eligible new names.

Frozen per protocol.md. Per-name train = bins < 2026-10-11 23:45 UTC
(purged 15 min before the 2026-10-12 test start), test = 2026-10-12..
2026-11-17. Identical rows per pair; scaler fit on train only.

Gap safety (added post-extraction, coverage-only, pre-scoring):
  * bins on non-usable days (missing fills/books/candles per
    usable_days.csv) are dropped BEFORE HAR so gaps cannot
    zero-fill trailing-RV features;
  * a bin is scored only if its full forward-target window
    (bin_end+1m .. bin_end+15m, i.e. the 16 minutes end..end+15)
    has book coverage in book_minutes.parquet — otherwise the
    ffill'd mid would silently understate fwd_rv_15m;
  * identical masks apply to XP and XPU (same rows per pair).
Writes out/preds_holdout.parquet + out/coverage_holdout.csv.
"""
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler

HERE = Path(__file__).resolve().parent
NS = HERE.parent
sys.path.insert(0, str(NS))
from analysis_common import U_COLS, X_COLS, transform  # noqa: E402

DATA = HERE / "data" / "clean" / "hyperliquid"
FEAT = DATA / "features"
OUT = HERE / "out"
OUT.mkdir(exist_ok=True)

TARGET = "fwd_rv_15m"
TEST_START = pd.Timestamp("2026-10-12", tz="UTC")
ANALYSIS_START = pd.Timestamp("2026-07-20", tz="UTC")
ANALYSIS_END = pd.Timestamp("2026-11-17 23:59", tz="UTC")
TRAIN_END = TEST_START - pd.Timedelta(minutes=15)   # purge boundary
HAR_LAGS = {"har_rv_15m": 3, "har_rv_1h": 12, "har_rv_24h": 288}
SEAS = ["sin_mod", "cos_mod"]
XP_COLS = X_COLS + list(HAR_LAGS) + SEAS
SETS = {"XP": XP_COLS, "XPU": XP_COLS + U_COLS}
RIDGE_ALPHA = 10.0


def add_har_season(df):
    """Causal trailing RV + TOD harmonics (identical to bench.py)."""
    out = pd.DataFrame(index=df.index)
    rv2 = df["x_rv"].astype(float).fillna(0.0).values ** 2
    cs = np.concatenate([[0.0], np.cumsum(rv2)])
    idx = np.arange(len(df))
    for name, k in HAR_LAGS.items():
        lo = np.clip(idx + 1 - k, 0, None)
        out[name] = np.sqrt(np.maximum(cs[idx + 1] - cs[lo], 0.0))
    mins = df["bin"].dt.hour * 60 + df["bin"].dt.minute
    ang = 2 * np.pi * mins.values / 1440.0
    out["sin_mod"] = np.sin(ang)
    out["cos_mod"] = np.cos(ang)
    return out


def build_frame(tag, usable_dates):
    df = pd.read_parquet(FEAT / f"features_{tag}.parquet") \
        .sort_values("bin").reset_index(drop=True)
    m = (df.bin >= ANALYSIS_START) & (df.bin <= ANALYSIS_END)
    df = df.loc[m].reset_index(drop=True)
    # drop unusable days BEFORE HAR -> no silent zero-vol across gaps
    df = df.loc[df.date.isin(usable_dates)] \
           .reset_index(drop=True)
    df = pd.concat([df, add_har_season(df).reset_index(drop=True)],
                   axis=1)
    return df


def target_covered_bins(df, covered_min):
    """Boolean array: forward 15-min target window fully book-covered.

    fwd_rv_15m sums squared 1-min mid returns with timestamps in
    (bin_end, bin_end+15m]; each needs book coverage at its own and
    the previous minute -> require covered minutes
    bin_end .. bin_end+15m inclusive (16 minutes). Bins failing this
    (book gaps, archive end) are excluded from scoring.
    """
    ends = (df.bin + pd.Timedelta(minutes=5))
    mins = covered_min  # set of tz-aware minute Timestamps
    last_cov = max(mins) if mins else None
    ok = np.ones(len(df), dtype=bool)
    for i, e_ts in enumerate(ends):
        if last_cov is not None and e_ts + pd.Timedelta(minutes=15) \
                > last_cov:
            ok[i] = False
            continue
        need = [e_ts + pd.Timedelta(minutes=k)
                for k in range(0, 16)]
        if not all(t in mins for t in need):
            ok[i] = False
    return ok


def ridge_pred(Xtr, ytr, Xte):
    sc = StandardScaler().fit(Xtr)
    m = Ridge(alpha=RIDGE_ALPHA).fit(sc.transform(Xtr), ytr)
    return m.predict(sc.transform(Xte))


def run_name(name, usable_dates, covered_min):
    tag = name.upper()
    t0 = time.time()
    a = build_frame(tag, usable_dates)
    n = len(a)
    y = a[TARGET].values.astype(float)
    cov_ok = target_covered_bins(a, covered_min)
    tr_mask = (a.bin < TRAIN_END).values & np.isfinite(y) & cov_ok
    te_mask = (a.bin >= TEST_START).values & np.isfinite(y) & cov_ok
    # identical rows per pair: require finite y on both (same mask)
    tr_idx = np.where(tr_mask)[0]
    te_idx = np.where(te_mask)[0]
    ytr, yte = y[tr_idx], y[te_idx]

    mats = transform(a, sorted(set(sum(SETS.values(), []))))
    rows, cov = [], {"name": name, "n": n,
                     "n_train": int(len(tr_idx)),
                     "n_test": int(len(te_idx)),
                     "train_first": str(a.bin.values[tr_idx[0]])
                     if len(tr_idx) else None,
                     "train_last": str(a.bin.values[tr_idx[-1]])
                     if len(tr_idx) else None,
                     "test_first": str(a.bin.values[te_idx[0]])
                     if len(te_idx) else None,
                     "test_last": str(a.bin.values[te_idx[-1]])
                     if len(te_idx) else None,
                     "n_bins_dropped_target_cov":
                         int(((a.bin >= TEST_START) & ~cov_ok).sum()),
                     "nan_target_test": int((~np.isfinite(y)
                                             [te_mask]).sum())}
    for sname, cols in SETS.items():
        Xall = mats[cols].values.astype(float)
        ptr = ridge_pred(Xall[tr_idx], ytr, Xall[te_idx])
        rows.append(pd.DataFrame({
            "name": name, "set": sname, "model": "ridge",
            "bin": a.bin.values[te_idx], "date": a.date.values[te_idx],
            "y": yte, "pred": ptr}))
        mse = float(np.mean((yte - ptr) ** 2))
        print(f"  {name} {sname}: test MSE {mse:.4e} "
              f"({time.time()-t0:.0f}s)", flush=True)
    return rows, cov


def main():
    elig = pd.read_csv(HERE / "cohort_eligible.csv")
    names = elig.loc[elig.eligible, "name"].tolist()
    print("eligible:", names, flush=True)

    ud = pd.read_csv(HERE / "usable_days.csv")
    usable = {nm: set(g.date) for nm, g in ud.groupby("name")}

    bm_path = HERE / "book_minutes.parquet"
    if not bm_path.exists():
        print("book_minutes.parquet missing -> run book_minutes.py",
              flush=True)
        return 1
    bm = pd.read_parquet(bm_path)
    bm["minute"] = pd.to_datetime(bm.minute, utc=True)
    covered = {coin: set(g.minute) for coin, g in
               bm.groupby("coin")}

    all_rows, covs = [], []
    for nm in names:
        coin = f"xyz:{nm}"
        fp = FEAT / f"features_{nm.upper()}.parquet"
        if not fp.exists():
            print(f"{nm}: features missing -> skip", flush=True)
            continue
        udates = usable.get(nm, set())
        cmins = covered.get(coin, set())
        print(f"{nm}: usable_days={len(udates)} "
              f"book_minutes={len(cmins)}", flush=True)
        rows, cov = run_name(nm, udates, cmins)
        all_rows += rows
        covs.append(cov)
    preds = pd.concat(all_rows, ignore_index=True)
    preds.to_parquet(OUT / "preds_holdout.parquet", index=False)
    pd.DataFrame(covs).to_csv(OUT / "coverage_holdout.csv",
                              index=False)
    print(f"wrote {len(preds)} pred rows", flush=True)


if __name__ == "__main__":
    sys.exit(main())
