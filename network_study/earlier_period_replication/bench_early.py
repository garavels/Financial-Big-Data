"""Locked early-period scoring: XP vs XPU ridge, orig 17 eligible.

Frozen per protocol.md. Train bins: bin_end+15m <= 2026-06-01 00:00
UTC (last train bin 2026-05-31 23:40). Test origins >= 2026-06-01 on
common eligible dates only. Usable-day mask before HAR; 16-minute
book-coverage rule for target windows; identical rows XP vs XPU.
Writes out_early/preds_early.parquet + coverage_early_holdout.csv.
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
OUT = HERE / "out_early"
OUT.mkdir(exist_ok=True)

TARGET = "fwd_rv_15m"
TEST_START = pd.Timestamp("2026-06-01", tz="UTC")
ANALYSIS_START = pd.Timestamp("2026-04-29", tz="UTC")
ANALYSIS_END = pd.Timestamp("2026-07-01 23:59", tz="UTC")
H_MIN = 15
HAR_LAGS = {"har_rv_15m": 3, "har_rv_1h": 12, "har_rv_24h": 288}
SEAS = ["sin_mod", "cos_mod"]
XP_COLS = X_COLS + list(HAR_LAGS) + SEAS
SETS = {"XP": XP_COLS, "XPU": XP_COLS + U_COLS}
RIDGE_ALPHA = 10.0


def add_har_season(df):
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
    df = df.loc[df.date.isin(usable_dates)] \
           .reset_index(drop=True)
    df = pd.concat([df, add_har_season(df).reset_index(drop=True)],
                   axis=1)
    return df


def cov_ok_bins(end_ns, cov_ns, H=H_MIN):
    """All H+1 minutes [end, end+H] book-covered (vectorized)."""
    hi = end_ns + H * 60 * 1_000_000_000
    l = np.searchsorted(cov_ns, end_ns, side="left")
    r = np.searchsorted(cov_ns, hi, side="right")
    return (r - l) == (H + 1)


def ridge_pred(Xtr, ytr, Xte):
    sc = StandardScaler().fit(Xtr)
    m = Ridge(alpha=RIDGE_ALPHA).fit(sc.transform(Xtr), ytr)
    return m.predict(sc.transform(Xte))


def run_name(name, usable_dates, common_dates, cov_ns):
    tag = name.upper()
    coin = f"xyz:{name}"
    t0 = time.time()
    a = build_frame(tag, usable_dates)
    n = len(a)
    y = a[TARGET].values.astype(float)
    end_ns = (a.bin + pd.Timedelta(minutes=5)) \
        .values.astype("datetime64[ns]").astype(np.int64)
    ok = cov_ok_bins(end_ns, cov_ns) & np.isfinite(y)
    purge_ok = (end_ns + H_MIN * 60 * 1_000_000_000
                <= TEST_START.value)
    tr_mask = purge_ok & ok
    te_mask = (a.bin >= TEST_START).values & ok & \
        a.date.isin(common_dates).values
    tr_idx, te_idx = np.where(tr_mask)[0], np.where(te_mask)[0]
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
                     "n_bins_dropped_cov":
                         int(((a.bin >= TEST_START) & ~ok).sum())}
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
    elig = pd.read_csv(HERE / "cohort_eligible_early.csv")
    names = elig.loc[elig.eligible, "name"].tolist()
    print("eligible:", names, flush=True)
    if not names:
        print("NO ELIGIBLE NAMES -> stop", flush=True)
        return 1
    common = pd.read_csv(HERE / "common_dates.csv").date.tolist()
    print(f"common test dates: {len(common)}", flush=True)

    ud = pd.read_csv(HERE / "usable_days_early.csv")
    usable = {nm: set(g.date) for nm, g in ud.groupby("name")}
    bm = pd.read_parquet(HERE / "book_minutes_early.parquet")
    bm["minute"] = pd.to_datetime(bm.minute, utc=True)
    cov_ns = {coin: np.sort(g.minute.values
                            .astype("datetime64[ns]").astype(np.int64))
              for coin, g in bm.groupby("coin")}

    all_rows, covs = [], []
    for nm in names:
        fp = FEAT / f"features_{nm.upper()}.parquet"
        if not fp.exists():
            print(f"{nm}: features missing -> skip", flush=True)
            continue
        rows, cov = run_name(nm, usable.get(nm, set()), common,
                             cov_ns.get(f"xyz:{nm}", np.array([], np.int64)))
        all_rows += rows
        covs.append(cov)
    preds = pd.concat(all_rows, ignore_index=True)
    preds.to_parquet(OUT / "preds_early.parquet", index=False)
    pd.DataFrame(covs).to_csv(OUT / "coverage_early_holdout.csv",
                              index=False)
    print(f"wrote {len(preds)} pred rows", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
