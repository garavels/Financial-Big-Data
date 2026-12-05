"""Cross-market volatility pilot: cash stock next-15-min RV.

Forecasts CASH realized variance (sum of squared 1-min log returns)
at 5-min origins during US regular session, using (A) cash-only,
(B) + perp market/basis, (C) + perp wallet activity. Frozen protocol
in protocol.md. Isolated; reads cached perp features + local cash
parquets only.
"""
import hashlib
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analysis_common import U_COLS

WB = Path(__file__).resolve().parent
DATA = WB / "data"
OUT = WB / "out"
FEAT = Path(__file__).resolve().parents[2] / "data" / "clean" / \
    "hyperliquid" / "features"
TICKERS = ["NVDA", "TSLA", "GOOGL"]

SEED = 7
N_BOOT = 1000
PURGE_NOTE = "targets session-contained -> day-split has no label overlap"

# ---------- cash session ----------
OPEN_MIN = 13 * 60 + 30          # 13:30 UTC (EDT)
CLOSE_MIN = 20 * 60              # 20:00 UTC
NMIN = CLOSE_MIN - OPEN_MIN      # 390
# origins j_T in bar-index units; T = OPEN + j_T minutes
ORIGINS = list(range(65, 376, 5))  # 14:35..19:45 UTC, 63/day
TARGET_FWD = 15                  # bars j_T..j_T+14 returns

PERP_X = ["x_ret", "x_ret_lag1", "x_rv", "x_rv_lag1", "x_vol",
          "x_ntrades", "x_ofi", "x_spread", "x_bookimb"]
LOG1P_PERP = {"x_vol", "x_ntrades"} | {"u_nwallets", "u_ntakers",
                                     "u_tradeszmean"}
CASH_COLS = ["cash_rv_15m", "cash_rv_1h", "cash_rv_sod", "cash_ret_15m",
             "cash_ret_sod", "cash_vol_15m", "minutes_open",
             "sin_mod", "cos_mod"]
SETS = {"A": CASH_COLS,
        "B": CASH_COLS + PERP_X + ["basis"],
        "C": CASH_COLS + PERP_X + ["basis"] + U_COLS}
ALPHAS = [0.3, 1, 3, 10, 30, 100]
HGB_GRID = [dict(learning_rate=lr, max_leaf_nodes=lv, l2_regularization=l2)
            for lr in (0.03, 0.06) for lv in (15, 31) for l2 in (0.0, 1.0)]


def load_cash(tag: str) -> pd.DataFrame:
    df = pd.read_parquet(DATA / f"{tag}_1m.parquet",
                         columns=["ts", "close", "volume"])
    ts = pd.to_datetime(df.ts, utc=True)
    df["date"] = ts.dt.date.astype(str)
    hm = ts.dt.hour * 60 + ts.dt.minute
    df = df[(df.date >= "2026-07-20") & (df.date <= "2026-10-23")
            & (hm >= OPEN_MIN) & (hm < CLOSE_MIN)].copy()
    df["minute_idx"] = ((ts.dt.hour * 60 + ts.dt.minute) - OPEN_MIN)
    return df.sort_values(["date", "ts"]).reset_index(drop=True)


def session_arrays(g: pd.DataFrame):
    """Return per-date arrays indexed by minute_idx 0..389 (NaN if absent)."""
    close = np.full(NMIN, np.nan)
    vol = np.full(NMIN, np.nan)
    idx = g.minute_idx.values.astype(int)
    close[idx] = g.close.values
    vol[idx] = g.volume.values
    return close, vol


def build_cash_panel() -> pd.DataFrame:
    """One row per (tag,date,origin). All bars must be present."""
    rows = []
    for tag in TICKERS:
        df = load_cash(tag)
        for date, g in df.groupby("date", sort=True):
            close, vol = session_arrays(g)
            ok_bar = np.isfinite(close)
            # minute log-returns r_j = log(C_j/C_{j-1}), j>=1
            with np.errstate(divide="ignore", invalid="ignore"):
                r = np.full(NMIN, np.nan)
                r[1:] = np.log(close[1:] / close[:-1])
            r[1:][~(ok_bar[1:] & ok_bar[:-1])] = np.nan
            cbase = close * vol  # dollar volume proxy
            for j in ORIGINS:
                # observed bars: 0..j-1 ; returns 1..j-1
                if j + TARGET_FWD - 1 > NMIN - 1:
                    continue
                # target bars j..j+14 returns need bars j-1..j+14
                need = np.arange(j - 1, j + TARGET_FWD)
                if not ok_bar[need].all():
                    continue
                # trailing windows need bars j-61..j-1 (for rv_1h)
                if j - 61 < 0 or not ok_bar[:j].all():
                    continue
                tgt = r[j:j + TARGET_FWD]
                if not np.isfinite(tgt).all():
                    continue
                rv15 = np.nansum(r[j - 15:j] ** 2)
                rv1h = np.nansum(r[j - 60:j] ** 2)
                rvsod = np.nansum(r[1:j] ** 2)
                ret15 = np.log(close[j - 1] / close[j - 16])
                retsod = np.log(close[j - 1] / close[0])
                vol15 = np.nanmean(cbase[j - 15:j])
                T = pd.Timestamp(2026, 1, 1, tz="UTC") + pd.Timedelta(
                    minutes=OPEN_MIN + j)
                # clock from actual date
                ts_origin = pd.Timestamp(f"{date}", tz="UTC") + \
                    pd.Timedelta(hours=13, minutes=30 + j)
                ang = 2 * np.pi * (ts_origin.hour * 60
                                   + ts_origin.minute) / 1440.0
                rows.append({
                    "tag": tag, "date": date,
                    "origin": ts_origin, "y": float(np.sum(tgt ** 2)),
                    "cash_rv_15m": float(rv15), "cash_rv_1h": float(rv1h),
                    "cash_rv_sod": float(rvsod), "cash_ret_15m": ret15,
                    "cash_ret_sod": retsod, "cash_vol_15m": float(vol15),
                    "minutes_open": float(j),
                    "sin_mod": np.sin(ang), "cos_mod": np.cos(ang),
                    "cash_rv_5m": float(np.nansum(r[j - 5:j] ** 2)),
                })
    return pd.DataFrame(rows)


def add_perp(panel: pd.DataFrame) -> pd.DataFrame:
    """Join perp 5-min-bin features ending at origin; add basis."""
    perp_frames = []
    for tag in TICKERS:
        f = pd.read_parquet(FEAT / f"features_{tag}.parquet",
                            columns=["bin", "px_last"] + PERP_X + U_COLS)
        f["bin_end"] = f.bin + pd.Timedelta(minutes=5)
        perp_frames.append(f)
    perp = pd.concat(perp_frames, ignore_index=True)
    perp["tag"] = np.repeat(TICKERS,
                            [len(x) for x in perp_frames])
    m = panel.merge(perp, left_on=["tag", "origin"],
                    right_on=["tag", "bin_end"], how="left",
                    suffixes=("", "_p"))
    # basis: log(perp px_last / cash close of bar stamped origin-1min)
    # vectorized lookup: close of bar at minute_idx = origin_min - 1
    m["_mi"] = (m.origin.dt.hour * 60 + m.origin.dt.minute
                - OPEN_MIN - 1).astype(int)
    closes = {}
    for tag in TICKERS:
        d = load_cash(tag)
        closes[tag] = {(r.date, int(r.minute_idx)): r.close
                       for r in d.itertuples()}
    cash_close = np.array([
        closes[t].get((d, mi), np.nan)
        for t, d, mi in zip(m.tag, m.date, m._mi)])
    m["basis"] = np.where(np.isfinite(m.px_last)
                          & np.isfinite(cash_close),
                          np.log(m.px_last / cash_close), np.nan)
    m = m.drop(columns=["_mi"])
    return m


def transform(df: pd.DataFrame, cols: list) -> pd.DataFrame:
    out = pd.DataFrame(index=df.index)
    for c in cols:
        v = df[c].astype(float)
        if c in LOG1P_PERP or c in {"cash_vol_15m", "u_nwallets",
                                    "u_ntakers", "u_tradeszmean"}:
            v = np.log1p(np.clip(v, 0, None))
        out[c] = v.fillna(0.0)
    return out


def fit_predict(model_kind, Xtr, ytr, Xva, params):
    if model_kind == "ridge":
        sc = StandardScaler().fit(Xtr)
        m = Ridge(alpha=params).fit(sc.transform(Xtr), ytr)
        return m.predict(sc.transform(Xva)), sc, m
    m = HistGradientBoostingRegressor(
        max_iter=200, early_stopping=False, random_state=SEED,
        **params).fit(Xtr, ytr)
    return m.predict(Xva), None, m


def run():
    t0 = time.time()
    OUT.mkdir(parents=True, exist_ok=True)
    # source audit
    audit = []
    for tag in TICKERS:
        p = DATA / f"{tag}_1m.parquet"
        audit.append({"file": p.name,
                      "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
                      "bytes": p.stat().st_size})
    pd.DataFrame(audit).to_csv(OUT / "source_audit.csv", index=False)

    cash = build_cash_panel()
    print(f"cash panel: {len(cash)} rows "
          f"({time.time()-t0:.0f}s)", flush=True)
    panel = add_perp(cash)
    # drop rows missing any perp join (shouldn't happen) or basis
    panel = panel.dropna(subset=["bin", "px_last"]).reset_index(drop=True)
    print(f"panel with perp: {len(panel)} rows", flush=True)
    panel.to_parquet(OUT / "panel.parquet", index=False)

    # contemporaneous RV diagnostic: perp x_rv vs cash 5m RV
    diag = []
    for tag in TICKERS:
        g = panel[panel.tag == tag]
        c = np.corrcoef(g.x_rv.fillna(0), g.cash_rv_5m)[0, 1]
        diag.append({"tag": tag, "n": len(g),
                     "rv_corr_perp_xrvs_cash5m": float(c)})
    pd.DataFrame(diag).to_csv(OUT / "diagnostics.csv", index=False)
    print(pd.DataFrame(diag).to_string(index=False), flush=True)

    # splits by date: 60/20/20 chronological
    dates = np.sort(panel.date.unique())
    n_d = len(dates)
    d_tr = set(dates[: int(n_d * 0.6)])
    d_va = set(dates[int(n_d * 0.6): int(n_d * 0.8)])
    d_te = set(dates[int(n_d * 0.8):])
    print(f"days: train {len(d_tr)} val {len(d_va)} test {len(d_te)}",
          flush=True)

    Xsets = {k: transform(panel, cols) for k, cols in SETS.items()}
    y = panel.y.values.astype(float)
    results = []   # holdout predictions
    tunelog = []

    # per-tag masks
    masks = {}
    for tag in TICKERS:
        sel = (panel.tag == tag).values
        masks[tag] = {
            "tr": sel & panel.date.isin(d_tr).values,
            "va": sel & panel.date.isin(d_va).values,
            "te": sel & panel.date.isin(d_te).values,
            "trva": sel & (panel.date.isin(d_tr | d_va)).values,
        }

    # ---- family selection: asset-equal mean val MSE on set B ----
    fam_val = {f: [] for f in ["ridge", "hgb"]}
    for tag in TICKERS:
        sel = (panel.tag == tag).values
        itr, iva = masks[tag]["tr"], masks[tag]["va"]
        ytr, yva = y[itr], y[iva]
        XB = Xsets["B"].values
        for fam in ["ridge", "hgb"]:
            cands = ALPHAS if fam == "ridge" else HGB_GRID
            bv, bp = np.inf, None
            for prm in cands:
                pv, _, _ = fit_predict(fam, XB[itr], ytr, XB[iva], prm)
                mse = np.mean((yva - pv) ** 2)
                if mse < bv:
                    bv, bp = mse, prm
            fam_val[fam].append(bv)
            tunelog.append({"tag": tag, "family": fam, "set": "B",
                            "stage": "family_select", "val_mse": bv,
                            "param": str(bp)})
    famB = min(fam_val, key=lambda f: np.mean(fam_val[f]))
    print("family val MSE (asset-equal):",
          {f: float(np.mean(v)) for f, v in fam_val.items()},
          "->", famB, flush=True)

    # ---- per-asset tuning of B, C (and A descriptive) in famB ----
    for tag in TICKERS:
        itr, iva, ite, itrva = (masks[tag][k] for k in
                                ["tr", "va", "te", "trva"])
        ytr, yva, yte = y[itr], y[iva], y[ite]
        cands = ALPHAS if famB == "ridge" else HGB_GRID

        def tune(setname):
            X = Xsets[setname].values
            bv, bp = np.inf, None
            for prm in cands:
                pv, _, _ = fit_predict(famB, X[itr], ytr, X[iva], prm)
                mse = np.mean((yva - pv) ** 2)
                if mse < bv:
                    bv, bp = mse, prm
            tunelog.append({"tag": tag, "family": famB, "set": setname,
                            "stage": "tune", "val_mse": bv,
                            "param": str(bp)})
            return bp

        prmB, prmC, prmA = tune("B"), tune("C"), tune("A")
        # final fit on train+val; day boundary has no label overlap
        # because targets are session-contained
        preds = {}
        for setname, prm in [("B", prmB), ("C", prmC), ("A", prmA)]:
            X = Xsets[setname].values
            pv, sc, m = fit_predict(famB, X[itrva], y[itrva],
                                    X[ite], prm)
            preds[setname] = pv
            results.append(pd.DataFrame({
                "tag": tag, "set": setname, "family": famB,
                "param": str(prm), "date": panel.date.values[ite],
                "y": yte, "pred": pv}))
        # baselines: persistence + HAR-linear on cash cols
        har_cols = ["cash_rv_15m", "cash_rv_1h", "cash_rv_sod",
                    "sin_mod", "cos_mod", "minutes_open"]
        idxh = [CASH_COLS.index(c) for c in har_cols]
        Xh = Xsets["A"].values[:, idxh]
        sc = StandardScaler().fit(Xh[itrva])
        mh = Ridge(alpha=1.0).fit(sc.transform(Xh[itrva]),
                                   y[itrva])
        ph = mh.predict(sc.transform(Xh[ite]))
        results.append(pd.DataFrame({
            "tag": tag, "set": "HAR", "family": "ridge",
            "param": "alpha=1", "date": panel.date.values[ite],
            "y": yte, "pred": ph}))
        pp = Xsets["A"].values[:, CASH_COLS.index("cash_rv_15m")]
        results.append(pd.DataFrame({
            "tag": tag, "set": "PERSIST", "family": "none",
            "param": "-", "date": panel.date.values[ite],
            "y": yte, "pred": pp[ite]}))
        print(f"{tag}: fam={famB} B_param={prmB} C_param={prmC} "
              f"({time.time()-t0:.0f}s)", flush=True)

    res = pd.concat(results, ignore_index=True)
    res.to_parquet(OUT / "holdout_preds.parquet", index=False)
    pd.DataFrame(tunelog).to_csv(OUT / "tuning_log.csv", index=False)

    # coverage
    cov = panel.groupby("tag").agg(
        n=("y", "size"),
        n_test=("date", lambda s: s.isin(d_te).sum()),
        dates=("date", "nunique"))
    cov.to_csv(OUT / "coverage.csv")
    print(cov, flush=True)
    print(f"done {time.time()-t0:.0f}s", flush=True)
    return panel, res, d_te


if __name__ == "__main__":
    run()
