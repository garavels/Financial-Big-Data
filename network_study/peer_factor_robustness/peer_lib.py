"""Shared library for peer-factor robustness (see protocol_peer.md)."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
NS = HERE.parent
ROOT = NS.parent
sys.path.insert(0, str(NS))
from analysis_common import U_COLS, X_COLS, transform  # noqa: E402

FEAT_ROOT = ROOT / "data" / "clean" / "hyperliquid" / "features"
FEAT_EARLY = NS / "earlier_period_replication" / "data" / "clean" / \
    "hyperliquid" / "features"
FEAT_ARCH = NS / "archival_new_names" / "data" / "clean" / "hyperliquid" \
    / "features"

ORIG17 = ["NVDA", "TSLA", "GOOGL", "INTC", "AMD", "MU", "AAPL", "MSFT",
          "AMZN", "META", "HOOD", "SNDK", "SKHX", "CRCL", "CRWV",
          "SPCX", "NBIS"]
NEW9 = ["SMSN", "MSTR", "MRVL", "MRNA", "CBRS", "KIOXIA", "COIN", "LITE",
        "RKLB"]
JUNE15 = [n for n in ORIG17 if n not in ("SPCX", "NBIS")]

TARGET = "fwd_rv_15m"
TEST_OCT_START = pd.Timestamp("2026-10-12", tz="UTC")
TEST_OCT_END = pd.Timestamp("2026-11-17 23:59", tz="UTC")
PURGE = pd.Timedelta(minutes=15)
HAR_LAGS = {"har_rv_15m": 3, "har_rv_1h": 12, "har_rv_24h": 288}
SEAS = ["sin_mod", "cos_mod"]
XP_COLS = X_COLS + list(HAR_LAGS) + SEAS
RIDGE_ALPHA = 10.0

PANELS = {
    "june15": dict(names=JUNE15, feat_dir=FEAT_EARLY,
                   analysis_start=pd.Timestamp("2026-04-29", tz="UTC"),
                   analysis_end=pd.Timestamp("2026-07-01 23:59", tz="UTC"),
                   train_row_start=pd.Timestamp("2026-05-01", tz="UTC"),
                   test_start=pd.Timestamp("2026-06-01", tz="UTC"),
                   test_end=pd.Timestamp("2026-06-30 23:59", tz="UTC"),
                   usable_csv=NS / "earlier_period_replication" /
                   "usable_days_early.csv",
                   bm_parquet=NS / "earlier_period_replication" /
                   "book_minutes_early.parquet",
                   common_csv=NS / "earlier_period_replication" /
                   "common_dates.csv"),
    "oct17": dict(names=ORIG17, feat_dir=FEAT_ROOT,
                  analysis_start=pd.Timestamp("2026-07-20", tz="UTC"),
                  analysis_end=TEST_OCT_END,
                  train_row_start=pd.Timestamp("2026-07-20", tz="UTC"),
                  test_start=TEST_OCT_START, test_end=TEST_OCT_END,
                  usable_csv=HERE / "usable_days_orig.csv",
                  bm_parquet=HERE / "book_minutes_orig.parquet",
                  common_csv=None),
    "oct9": dict(names=NEW9, feat_dir=FEAT_ARCH,
                 analysis_start=pd.Timestamp("2026-07-20", tz="UTC"),
                 analysis_end=TEST_OCT_END,
                 train_row_start=pd.Timestamp("2026-07-20", tz="UTC"),
                 test_start=TEST_OCT_START, test_end=TEST_OCT_END,
                 usable_csv=NS / "archival_new_names" /
                 "usable_days.csv",
                 bm_parquet=NS / "archival_new_names" /
                 "book_minutes.parquet",
                 common_csv=None),
}


def load_rv15(feat_dir, name):
    """Trailing 15m RV per bin on the FULL feature grid (causal)."""
    df = pd.read_parquet(feat_dir / f"features_{name.upper()}.parquet",
                         columns=["bin", "x_rv"]).sort_values("bin")
    x = df["x_rv"].astype(float)
    rv15 = np.sqrt(x ** 2 + x.shift(1) ** 2 + x.shift(2) ** 2)
    return pd.Series(rv15.values, index=pd.DatetimeIndex(df["bin"]))


def rv_panel(feat_dir, names):
    """DataFrame: index=union bin grid, columns=names -> rv15."""
    ser = {n: load_rv15(feat_dir, n) for n in names}
    wide = pd.DataFrame(ser).sort_index()
    return wide


def fit_peer_factors(wide, names, g_bins):
    """Fit per-name peer PC1 + EW on common train rows g_bins only.

    wide: bins x names rv15 (NaN allowed). g_bins: Index of common
    train rows where every name's rv15 is finite.
    Returns dict name -> fit record (all frozen, train-only).
    """
    g = wide.loc[g_bins]
    assert np.isfinite(g.values).all(), "G must be complete"
    fits = {}
    for n in names:
        peers = [p for p in names if p != n]
        Z = g[peers].copy()
        mu = Z.mean()
        sd = Z.std(ddof=0).replace(0, np.nan)
        Zs = (Z - mu) / sd
        # PCA on correlation matrix (equivalent: SVD of standardized)
        C = np.corrcoef(Zs.values, rowvar=False)
        evals, evecs = np.linalg.eigh(C)
        order = np.argsort(evals)[::-1]
        evals, evecs = evals[order], evecs[:, order]
        w = evecs[:, 0]
        if w.sum() < 0:
            w = -w
        share = float(evals[0] / evals.sum())
        # loading stability: refit PC1 on first/second half of G
        h = len(g_bins) // 2
        stab = np.nan
        try:
            ws = []
            for sub in (g_bins[:h], g_bins[h:]):
                Zsub = wide.loc[sub, peers]
                Zsub = (Zsub - mu) / sd
                Cs = np.corrcoef(Zsub.values, rowvar=False)
                ev, V = np.linalg.eigh(Cs)
                wsub = V[:, np.argmax(ev)]
                if wsub.sum() < 0:
                    wsub = -wsub
                ws.append(wsub)
            stab = float(np.dot(ws[0], ws[1]) /
                         (np.linalg.norm(ws[0]) * np.linalg.norm(ws[1])))
        except Exception:
            pass
        fits[n] = dict(peers=peers, mu=mu, sd=sd, w=w,
                       eig_share=share, eig_top=float(evals[0]),
                       stab=stab, n_peers=len(peers))
    return fits


def factor_series(wide, fit):
    """F and FEW series over the full grid using FROZEN stats."""
    peers = fit["peers"]
    P = wide[peers]
    Z = (P - fit["mu"]) / fit["sd"]
    fvalid = Z.notna().all(axis=1)
    F = (Z * fit["w"]).sum(axis=1)
    FEW = Z.mean(axis=1)
    F = F.where(fvalid)
    FEW = FEW.where(fvalid)
    return F, FEW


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


def target_covered_bins(ends, covered_min):
    mins = covered_min
    last_cov = max(mins) if mins else None
    ok = np.ones(len(ends), dtype=bool)
    for i, e_ts in enumerate(ends):
        if last_cov is not None and e_ts + pd.Timedelta(minutes=15) \
                > last_cov:
            ok[i] = False
            continue
        need = [e_ts + pd.Timedelta(minutes=k) for k in range(0, 16)]
        if not all(t in mins for t in need):
            ok[i] = False
    return ok


def build_frame(feat_dir, name, cfg, usable_dates):
    df = pd.read_parquet(feat_dir / f"features_{name.upper()}.parquet") \
        .sort_values("bin").reset_index(drop=True)
    m = (df.bin >= cfg["analysis_start"]) & \
        (df.bin <= cfg["analysis_end"])
    df = df.loc[m].reset_index(drop=True)
    df = df.loc[df.date.isin(usable_dates)].reset_index(drop=True)
    df = pd.concat([df, add_har_season(df).reset_index(drop=True)],
                   axis=1)
    return df


def masks_for(a, cfg, common_dates, covered_min, fvalid=None):
    """Return tr_mask, te_mask (native) and trF/teF (matched)."""
    y = a[TARGET].values.astype(float)
    ends = a.bin + pd.Timedelta(minutes=5)
    cov_ok = target_covered_bins(ends, covered_min)
    tr_mask = ((a.bin >= cfg["train_row_start"]).values &
               (a.bin < cfg["test_start"] - PURGE).values &
               np.isfinite(y) & cov_ok)
    te_mask = ((a.bin >= cfg["test_start"]).values &
               (a.bin <= cfg["test_end"]).values &
               a.date.isin(common_dates).values &
               np.isfinite(y) & cov_ok)
    if fvalid is None:
        return tr_mask, te_mask, tr_mask, te_mask
    fv = fvalid.values if hasattr(fvalid, "values") else fvalid
    return tr_mask, te_mask, tr_mask & fv, te_mask & fv


def ridge_pred(Xtr, ytr, Xte, alpha=RIDGE_ALPHA):
    from sklearn.linear_model import Ridge
    from sklearn.preprocessing import StandardScaler
    sc = StandardScaler().fit(Xtr)
    m = Ridge(alpha=alpha).fit(sc.transform(Xtr), ytr)
    return m.predict(sc.transform(Xte))
