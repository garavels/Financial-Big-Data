"""Workshop benchmark: wallet activity vs genuine counterparty topology.

Target: fwd_rv_15m (15-min forward realized volatility, vol scale).
Nested feature sets XP < XPU < XPZ(real) / XPZS(placebo) on identical
rows/folds; models: persistence, HAR-linear ridge, ridge, histogram
gradient boosting. Chronological expanding CV inside train (diagnostic)
+ locked 70/30 test with 3-bin label-overlap purge. See audit_protocol.md.
"""
import argparse
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analysis_common import (U_COLS, X_COLS, Z_COLS, analysis_frame,
                             load_features, transform)
from config import COIN_TAG

WB = Path(__file__).resolve().parent
OUT = WB / "out"
TARGET = "fwd_rv_15m"
PURGE = 3                 # 15-min label / 5-min bins
N_BOOT = 500
SEED = 7
MIN_TRAIN_FRAC = 0.30
N_FOLDS = 4

HAR_LAGS = {"har_rv_15m": 3, "har_rv_1h": 12, "har_rv_24h": 288}
SEAS = ["sin_mod", "cos_mod"]

XP_COLS = X_COLS + list(HAR_LAGS) + SEAS
SETS = {
    "XP": XP_COLS,
    "XPU": XP_COLS + U_COLS,
    "XPZ": XP_COLS + U_COLS + Z_COLS,
    "XPZS": XP_COLS + U_COLS + Z_COLS,   # Z values from placebo file
}
HAR_LIN_COLS = ["har_rv_15m", "har_rv_1h", "har_rv_24h"] + SEAS + ["us_open"]

HGB_PARAMS = dict(max_iter=200, learning_rate=0.05, max_leaf_nodes=31,
                  l2_regularization=1.0, early_stopping=False,
                  random_state=SEED)
RIDGE_ALPHA = 10.0
HAR_ALPHA = 1.0


def add_har_season(df: pd.DataFrame) -> pd.DataFrame:
    """Causal trailing RV (from contemporaneous x_rv) + TOD harmonics.
    Computed on the FULL frame (incl. warmup) before window filtering."""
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


def build_frames(tag: str):
    """Return (real_df, placebo_df) aligned on bin, analysis window."""
    df_r = load_features(tag, placebo=False).sort_values("bin")
    df_p = load_features(tag, placebo=True).sort_values("bin")
    har_r = add_har_season(df_r)
    har_p = add_har_season(df_p)  # identical: same x_rv
    df_r = pd.concat([df_r.reset_index(drop=True),
                      har_r.reset_index(drop=True)], axis=1)
    df_p = pd.concat([df_p.reset_index(drop=True),
                      har_p.reset_index(drop=True)], axis=1)
    a_r = analysis_frame(df_r)
    a_p = analysis_frame(df_p)
    assert len(a_r) == len(a_p) and (a_r.bin.values == a_p.bin.values).all()
    return a_r, a_p


def design_matrices(a_r, a_p):
    """Transformed feature frames for each info set, aligned on index."""
    d_r = transform(a_r, sorted(set(sum(SETS.values(), []))))
    # placebo: X/U cols identical to real; Z cols from placebo frame
    z_cols_p = transform(a_p, Z_COLS)
    z_cols_r = d_r[Z_COLS]
    d_r["zsrc"] = "real"
    mats = {}
    for name, cols in SETS.items():
        if name == "XPZS":
            base = d_r[XP_COLS + U_COLS]
            mats[name] = pd.concat([base.reset_index(drop=True),
                                    z_cols_p.reset_index(drop=True)],
                                   axis=1)[cols]
        else:
            mats[name] = d_r[cols]
    return mats, d_r


def ridge_fit(Xtr, ytr, Xte, alpha=RIDGE_ALPHA):
    sc = StandardScaler().fit(Xtr)
    m = Ridge(alpha=alpha).fit(sc.transform(Xtr), ytr)
    return m.predict(sc.transform(Xte))


def hgb_fit(Xtr, ytr, Xte):
    m = HistGradientBoostingRegressor(**HGB_PARAMS).fit(Xtr, ytr)
    return m.predict(Xte)


def persist_pred(Xtr, ytr, Xte, cols, har_idx):
    return Xte[:, har_idx].copy()


def model_preds(Xtr, ytr, Xte, cols, model):
    if model == "persist":
        return persist_pred(Xtr, ytr, Xte, cols, cols.index("har_rv_15m"))
    if model == "har_lin":
        sub = [c for c in HAR_LIN_COLS]
        idx = [cols.index(c) for c in sub]
        return ridge_fit(Xtr[:, idx], ytr, Xte[:, idx], alpha=HAR_ALPHA)
    if model == "ridge":
        return ridge_fit(Xtr, ytr, Xte)
    if model == "hgb":
        return hgb_fit(Xtr, ytr, Xte)
    raise ValueError(model)


def expanding_cv(X, y, cols, model, n_folds=N_FOLDS,
                 min_frac=MIN_TRAIN_FRAC, purge=PURGE):
    """Chronological expanding CV inside train -> OOF preds + MSE."""
    n = len(y)
    start = int(n * min_frac)
    fracs = np.linspace(start / n, 1.0, n_folds + 1)
    cuts = [int(f * n) for f in fracs]
    oof = np.full(n, np.nan)
    for i in range(n_folds):
        c0, c1 = cuts[i], cuts[i + 1]
        fit_end = max(c0 - purge, int(n * 0.2))
        if fit_end <= 10 or c1 <= fit_end:
            continue
        ptr = model_preds(X[:fit_end], y[:fit_end], X[c0:c1],
                          cols, model)
        oof[c0:c1] = ptr
    m = np.isfinite(oof)
    return float(np.mean((y[m] - oof[m]) ** 2)), int(m.sum())


def run_coin(tag: str):
    t0 = time.time()
    a_r, a_p = build_frames(tag)
    mats, _ = design_matrices(a_r, a_p)
    n = len(a_r)
    cut = int(n * 0.7)
    y = a_r[TARGET].values.astype(float)
    valid = np.isfinite(y)
    # identical row mask: finite target (features already fillna'd)
    tr_all = np.arange(cut)[valid[:cut]]
    te_all = np.arange(cut, n)[valid[cut:]]
    # label-overlap purge: drop last PURGE train bins
    tr_v = tr_all[tr_all < cut - PURGE]
    te_v = te_all
    ytr, yte = y[tr_v], y[te_v]
    dates_te = a_r["date"].values[te_v]

    pred_rows, cv_rows, miss_rows = [], [], []
    miss_rows.append({"tag": tag, "n": n, "n_train": len(tr_v),
                      "n_test": len(te_v),
                      "test_first": str(a_r.bin.values[te_v[0]]),
                      "test_last": str(a_r.bin.values[te_v[-1]]),
                      "nan_target_test": int((~valid[cut:]).sum()),
                      "zero_target_test": int((yte == 0).sum())})

    for sname, cols in SETS.items():
        F = mats[sname]
        Xall = F.values.astype(float)
        Xtr, Xte = Xall[tr_v], Xall[te_v]
        # baselines once on XP; nested comparison uses ridge+hgb on all sets
        models = (["persist", "har_lin", "ridge", "hgb"] if sname == "XP"
                  else ["ridge", "hgb"])
        for model in models:
            # expanding CV diagnostic on train
            cv_mse, cv_n = expanding_cv(Xtr, ytr, cols, model)
            cv_rows.append({"tag": tag, "set": sname, "model": model,
                            "cv_mse": cv_mse, "cv_n": cv_n})
            # locked test prediction (refit on all purged-train rows)
            ptr = model_preds(Xtr, ytr, Xte, cols, model)
            pred_rows.append(pd.DataFrame({
                "tag": tag, "set": sname, "model": model,
                "bin": a_r.bin.values[te_v], "date": dates_te,
                "y": yte, "pred": ptr}))
            print(f"  {tag} {sname} {model}: test mse "
                  f"{np.mean((yte-ptr)**2):.4e} ({time.time()-t0:.0f}s)",
                  flush=True)

    return (pd.concat(pred_rows, ignore_index=True),
            pd.DataFrame(cv_rows), pd.DataFrame(miss_rows))


def qlike(y, p):
    yv = np.clip(y, 1e-10, None) ** 2
    pv = np.clip(p, 1e-8, None) ** 2
    r = yv / pv
    return float(np.mean(r - np.log(r) - 1.0))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--coins", nargs="*", default=None)
    ap.add_argument("--tag", default="run")
    args = ap.parse_args()
    tags = args.coins or list(COIN_TAG.values())
    OUT.mkdir(parents=True, exist_ok=True)

    all_preds, all_cv, all_miss = [], [], []
    for tag in tags:
        print(f"=== {tag} ===", flush=True)
        p, c, m = run_coin(tag)
        all_preds.append(p); all_cv.append(c); all_miss.append(m)

    preds = pd.concat(all_preds, ignore_index=True)
    preds.to_parquet(OUT / f"preds_{args.tag}.parquet", index=False)
    pd.concat(all_cv).to_csv(OUT / f"cv_{args.tag}.csv", index=False)
    pd.concat(all_miss).to_csv(OUT / f"coverage_{args.tag}.csv",
                               index=False)

    # ---- per-asset metrics ----
    rows = []
    for (tag, sname, model), g in preds.groupby(["tag", "set", "model"]):
        mse = float(np.mean((g.y - g.pred) ** 2))
        rows.append({"tag": tag, "set": sname, "model": model,
                     "mse": mse, "qlike": qlike(g.y.values, g.pred.values),
                     "n": len(g)})
    met = pd.DataFrame(rows)
    met.to_csv(OUT / f"metrics_{args.tag}.csv", index=False)
    print(met.pivot_table(index=["tag", "model"], columns="set",
                          values="mse").round(8).to_string(), flush=True)


if __name__ == "__main__":
    main()
