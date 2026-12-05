"""State-conditional expected returns: do GMM states separate fwd returns?

For each coin x info set (A=X, B=X|U, C=X|U|Z, BIC-K GMM from
cluster.py), assign hard states via posterior argmax and report
train/test mean fwd_ret_5m / fwd_rv_15m per state. Compares how well
each info set separates return regimes (spread of state means,
between-state variance share).
"""
import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from analysis_common import (SETS, analysis_frame, load_features,
                             split_idx, transform)
from config import FIG
from predict import COIN_TAGS


def main():
    with open(FIG / "gmm_store.pkl", "rb") as f:
        store = pickle.load(f)

    rows = []
    for tag in COIN_TAGS:
        df = analysis_frame(load_features(tag))
        allcols = sorted(set(sum(SETS.values(), [])))
        dft = transform(df, allcols)
        n = len(df)
        tr, te = split_idx(n)
        trm = np.zeros(n, bool); trm[tr] = True
        tem = np.zeros(n, bool); tem[te] = True
        ret = df["fwd_ret_5m"].values.astype(float)
        rv = df["fwd_rv_15m"].values.astype(float)
        for sname, cols in SETS.items():
            model, k = store[tag]["gmm"][(sname, "bic")]
            scaler = store[tag]["scalers"][sname]
            X = dft[cols].values
            proba = model.predict_proba(scaler.transform(X))
            hard = proba.argmax(1)
            for period, mask in [("train", trm), ("test", tem)]:
                for s in range(k):
                    m = mask & (hard == s)
                    cnt = int(m.sum())
                    if cnt < 30:
                        continue
                    rows.append({
                        "tag": tag, "set": sname, "state": s,
                        "period": period, "n": cnt,
                        "share": cnt / mask.sum(),
                        "mean_ret": np.nanmean(ret[m]),
                        "mean_rv": np.nanmean(rv[m]),
                        "mean_absret": np.nanmean(np.abs(ret[m])),
                    })
        print(f"{tag} done", flush=True)

    res = pd.DataFrame(rows)
    res.to_csv(FIG / "state_returns.csv", index=False)

    # ---- summary: separation quality per coin x set (test period) ----
    te = res[res.period == "test"]
    summ = []
    for (tag, sname), g in te.groupby(["tag", "set"]):
        # weighted between-state variance of mean returns
        w = g["share"].values
        mr = g["mean_ret"].values
        mrv = g["mean_rv"].values
        mu = np.sum(w * mr)
        bvar = np.sum(w * (mr - mu) ** 2)
        spread = mr.max() - mr.min()
        summ.append({"tag": tag, "set": sname,
                     "ret_spread": spread,
                     "between_var": bvar,
                     "rv_spread": mrv.max() - mrv.min(),
                     "n_states": len(g)})
    s = pd.DataFrame(summ)
    piv = s.pivot_table(index="tag", columns="set",
                        values=["ret_spread", "between_var", "rv_spread"])
    print("\n=== test-period state-mean fwd_ret spread (max-min) ===")
    print(piv["ret_spread"].round(6).to_string())
    print("\n=== between-state variance of state mean returns ===")
    print(piv["between_var"].round(10).to_string())
    s.to_csv(FIG / "state_sep.csv", index=False)

    # per-state detail for a few coins
    for tag in ["NVDA", "TSLA", "HOOD", "SKHX"]:
        print(f"\n=== {tag} test states (set C) ===")
        print(te[(te.tag == tag) & (te["set"] == "C")]
              .sort_values("mean_ret")[
                  ["state", "share", "mean_ret", "mean_rv",
                   "mean_absret"]].round(6).to_string(index=False))


if __name__ == "__main__":
    main()
