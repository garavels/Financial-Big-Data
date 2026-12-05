"""Pooled cross-coin analysis: same B-vs-C question on 3x data.

Per-coin transform + per-coin (train-only) standardization -> pooled
feature matrix -> diagonal GMM (A/B/C) + ridge (direct/posterior) ->
paired block bootstrap. Coin dummies included as controls in ridge.
"""
import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.metrics import r2_score
from sklearn.mixture import GaussianMixture
from sklearn.preprocessing import StandardScaler

sys.path.insert(0, str(Path(__file__).resolve().parent))
from analysis_common import SETS, TARGETS, analysis_frame, load_features, \
    split_idx, transform
from config import BOOT_BLOCK, COIN_TAG, FIG, N_BOOT, RIDGE_ALPHA, SEED
from predict import block_boot_diff, eval_model

TAGS = list(COIN_TAG.values())
K_RANGE = range(2, 7)


def pooled_frame(placebo=False):
    """Return pooled transformed+per-coin-standardized features and meta."""
    dfs = []
    metas = []
    for tag in TAGS:
        df = analysis_frame(load_features(tag, placebo=placebo))
        allcols = sorted(set(sum(SETS.values(), [])))
        dft = transform(df, allcols)
        # per-coin standardization using TRAIN rows only
        n = len(df)
        tr, _ = split_idx(n)
        sc = StandardScaler().fit(dft.values[tr])
        dft_s = pd.DataFrame(sc.transform(dft.values), columns=dft.columns)
        dft_s["bin"] = df["bin"].values
        dft_s["coin"] = tag
        for t in TARGETS:
            dft_s[t] = df[t].values
        dft_s["us_open"] = df["us_open"].values
        dfs.append(dft_s)
        metas.append((tag, n))
    pool = pd.concat(dfs, ignore_index=True).sort_values(
        ["bin", "coin"]).reset_index(drop=True)
    return pool


def coin_dummies(pool):
    return pd.get_dummies(pool["coin"], prefix="c", drop_first=True
                          ).astype(float).values


def run(placebo=False, seed=SEED):
    suffix = "_placebo" if placebo else ""
    pool = pooled_frame(placebo)
    n = len(pool)
    # chronological split by TIME: sort by bin already; each timestamp has
    # 3 rows (one per coin). Use time-based cut.
    bins = pool["bin"].unique()
    cut_bin = bins[int(len(bins) * 0.7)]
    tr = np.flatnonzero(pool["bin"].values < cut_bin)
    te = np.flatnonzero(pool["bin"].values >= cut_bin)
    print(f"pooled{suffix}: {n} rows, train {len(tr)}, test {len(te)}, "
          f"cut {cut_bin}", flush=True)

    Cd = coin_dummies(pool)
    rows, boots = [], []
    store = {}
    for sname, cols in SETS.items():
        X = pool[cols].values
        sc = StandardScaler().fit(X[tr])  # already per-coin z; pooled rescales
        Xs = sc.transform(X)
        store[sname] = sc
        models, bics = {}, {}
        for k in K_RANGE:
            g = GaussianMixture(n_components=k, covariance_type="diag",
                                n_init=3, max_iter=300, reg_covar=1e-6,
                                random_state=seed).fit(Xs[tr])
            models[k] = g
            bics[k] = g.bic(Xs[tr])
        kstar = min(bics, key=bics.get)
        store[f"{sname}_model"] = models[kstar]
        store[f"{sname}_K"] = kstar
        print(f"  {sname}: BIC { {k: round(v) for k,v in bics.items()} } "
              f"-> K*={kstar}", flush=True)

    for target in TARGETS:
        y = pool[target].values.astype(float)
        valid = np.isfinite(y)
        tr_v = tr[valid[tr]]
        te_v = te[valid[te]]
        if target == "fwd_rv_15m" and len(tr_v) > 6:
            # drop last 2 time-bins (~6 rows) whose targets overlap test
            last_bins = pool["bin"].values[tr_v[-1]]
            cutoff = last_bins - pd.Timedelta(minutes=10)
            tr_v = tr_v[pool["bin"].values[tr_v] < cutoff]
        ytr, yte = y[tr_v], y[te_v]
        for sname, cols in SETS.items():
            X = pool[cols].values
            sc = store[sname]
            Xtr, Xte = sc.transform(X[tr_v]), sc.transform(X[te_v])
            # direct + coin dummies + us_open
            Dtr = np.column_stack([Xtr, Cd[tr_v],
                                   pool["us_open"].values[tr_v]])
            Dte = np.column_stack([Xte, Cd[te_v],
                                   pool["us_open"].values[te_v]])
            m = Ridge(alpha=RIDGE_ALPHA).fit(Dtr, ytr)
            met, _, _ = eval_model(ytr, yte, m.predict(Dtr),
                                   m.predict(Dte), target)
            rows.append({"placebo": placebo, "target": target, "set": sname,
                         "approach": "direct", **met})
            # posterior
            gm = store[f"{sname}_model"]
            proba_tr = gm.predict_proba(Xtr)
            proba_te = gm.predict_proba(Xte)
            Ptr = np.column_stack([proba_tr, Cd[tr_v],
                                   pool["us_open"].values[tr_v]])
            Pte = np.column_stack([proba_te, Cd[te_v],
                                   pool["us_open"].values[te_v]])
            mp = Ridge(alpha=RIDGE_ALPHA).fit(Ptr, ytr)
            metp, _, _ = eval_model(ytr, yte, mp.predict(Ptr),
                                    mp.predict(Pte), target)
            rows.append({"placebo": placebo, "target": target, "set": sname,
                         "approach": "posterior", **metp})
            # stash test losses for bootstrap
            store.setdefault("loss", {})[(target, sname, "direct")] = (
                yte, m.predict(Dte))
            store["loss"][(target, sname, "posterior")] = (
                yte, mp.predict(Pte))

    res = pd.DataFrame(rows)
    res.to_csv(FIG / f"pool_pred{suffix}.csv", index=False)

    # paired block bootstrap C vs B (block ~ 1 day = 288 bins x n coins)
    block = BOOT_BLOCK * len(TAGS)
    for target in TARGETS:
        for approach in ["direct", "posterior"]:
            yb, pb = store["loss"][(target, "B", approach)]
            yc, pc = store["loss"][(target, "C", approach)]
            lb, lc = (yb - pb) ** 2, (yc - pc) ** 2
            d, lo, hi = block_boot_diff(lb, lc, block=block, seed=seed)
            boots.append({"placebo": placebo, "target": target,
                          "approach": approach, "delta_mse": d,
                          "ci_lo": lo, "ci_hi": hi,
                          "mse_B": lb.mean(), "mse_C": lc.mean()})
    boot = pd.DataFrame(boots)
    boot.to_csv(FIG / f"pool_boot{suffix}.csv", index=False)
    print(res.pivot_table(index=["target", "set", "approach"],
                          values=["r2", "rmse"]).round(5).to_string(),
          flush=True)
    print(boot.round(8).to_string(), flush=True)
    return res, boot


def main():
    run(placebo=False)
    run(placebo=True)


if __name__ == "__main__":
    main()
