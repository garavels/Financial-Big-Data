"""Minimal predictive experiment: does Z improve forecasts?

Ridge regression, two approaches per information set S in {A,B,C}:
  direct   - ridge on the (standardized) feature matrix of S
  posterior- ridge on the GMM posterior state probabilities of S
            (+ us_open control)

Targets: fwd_ret_5m (5-min log mid return), fwd_rv_15m (15-min realized
vol from 1-min mids). Chronological 70/30 split per coin; for the 15-min
target the last two training bins are dropped because their target windows
overlap the test period.

Metrics: out-of-sample R^2, MAE, RMSE (+ QLIKE for vol). Incremental
performance B vs C assessed with paired block-bootstrap CIs on the test
set (block = 288 bins ~ 1 day).

Placebo: if features_{TAG}_placebo.parquet exists, the same pipeline is
rerun with counterparty-scrambled Z features (same K as real C-bic).
"""
import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.mixture import GaussianMixture
from sklearn.preprocessing import StandardScaler

sys.path.insert(0, str(Path(__file__).resolve().parent))
from analysis_common import (SETS, TARGETS, analysis_frame, load_features,
                             split_idx, transform)
from config import (BOOT_BLOCK, COIN_TAG, FIG, N_BOOT, RIDGE_ALPHA, SEED)

COIN_TAGS = list(COIN_TAG.values())
GMM_PKL = FIG / "gmm_store.pkl"


def block_boot_diff(loss_b, loss_c, block=BOOT_BLOCK, n_boot=N_BOOT,
                    seed=SEED):
    """Paired moving-block bootstrap CI for mean(loss_c - loss_b)."""
    n = len(loss_b)
    rng = np.random.default_rng(seed)
    nblocks = int(np.ceil(n / block))
    maxstart = n - block
    diffs = np.empty(n_boot)
    for i in range(n_boot):
        idx = []
        for _ in range(nblocks):
            s = rng.integers(0, maxstart + 1)
            idx.extend(range(s, s + block))
        idx = np.array(idx[:n])
        diffs[i] = loss_c[idx].mean() - loss_b[idx].mean()
    lo, hi = np.percentile(diffs, [2.5, 97.5])
    return diffs.mean(), lo, hi


def eval_model(ytr, yte, pred_tr, pred_te, target):
    mse = np.mean((yte - pred_te) ** 2)
    mae = mean_absolute_error(yte, pred_te)
    r2 = r2_score(yte, pred_te)
    row = {"rmse": np.sqrt(mse), "mse": mse, "mae": mae, "r2": r2}
    if "rv" in target:
        p = np.clip(pred_te, 1e-12, None)
        yt = np.clip(yte, 1e-12, None)
        row["qlike"] = np.mean(yt / p - np.log(yt / p) - 1)
    return row, (yte - pred_te) ** 2, np.abs(yte - pred_te)


def run_tag(tag, placebo=False):
    df = analysis_frame(load_features(tag, placebo=placebo))
    n = len(df)
    tr, te = split_idx(n)
    allcols = sorted(set(sum(SETS.values(), [])))
    dft = transform(df, allcols)
    suffix = "_placebo" if placebo else ""
    rows = []
    detail = {}

    # GMM posteriors
    gmm_info = {}
    if not placebo and GMM_PKL.exists():
        with open(GMM_PKL, "rb") as f:
            store = pickle.load(f)
        gmm_info = store[tag]["gmm"]
        scalers = store[tag]["scalers"]

    for target in TARGETS:
        y = df[target].values.astype(float)
        valid = np.isfinite(y)
        # drop rows with NaN target
        tr_v = tr[valid[tr]]
        te_v = te[valid[te]]
        if target == "fwd_rv_15m" and len(tr_v) > 2:
            # drop last 2 train bins: their 15-min targets reach into test
            tr_v = tr_v[:-2]
        ytr, yte = y[tr_v], y[te_v]

        for sname, cols in SETS.items():
            # ---------- direct features ----------
            X = dft[cols].values
            sc = StandardScaler().fit(X[tr_v])
            Xtr, Xte = sc.transform(X[tr_v]), sc.transform(X[te_v])
            m = Ridge(alpha=RIDGE_ALPHA).fit(Xtr, ytr)
            pred_tr, pred_te = m.predict(Xtr), m.predict(Xte)
            met, l2_tr, l1_tr = eval_model(ytr, yte, pred_tr, pred_te,
                                           target)
            rows.append({"tag": tag, "placebo": placebo, "target": target,
                         "set": sname, "approach": "direct", **met})
            detail[(target, sname, "direct")] = (yte, pred_te)

            # ---------- GMM posteriors ----------
            if not placebo:
                model, k = gmm_info[(sname, "bic")]
                scaler = scalers[sname]
                proba = model.predict_proba(scaler.transform(X))
                P = np.column_stack([proba, dft["us_open"].values])
                mp = Ridge(alpha=RIDGE_ALPHA).fit(P[tr_v], ytr)
                pp_tr, pp_te = mp.predict(P[tr_v]), mp.predict(P[te_v])
                metp, _, _ = eval_model(ytr, yte, pp_tr, pp_te, target)
                rows.append({"tag": tag, "placebo": placebo,
                             "target": target, "set": sname,
                             "approach": "posterior", **metp})
                detail[(target, sname, "posterior")] = (yte, pp_te)

        # store test predictions for bootstrap
        detail[f"te_idx_{target}"] = te_v

    res = pd.DataFrame(rows)
    res.to_csv(FIG / f"pred_results_{tag}{suffix}.csv", index=False)

    # ---------- paired block bootstrap: C vs B ----------
    boot_rows = []
    for target in TARGETS:
        y = df[target].values.astype(float)
        valid = np.isfinite(y)
        te_v = detail[f"te_idx_{target}"]
        yte = y[te_v]
        for approach in ["direct", "posterior"]:
            if placebo and approach == "posterior":
                continue
            yb, pb = detail[(target, "B", approach)]
            yc, pc = detail[(target, "C", approach)]
            lb = (yb - pb) ** 2
            lc = (yc - pc) ** 2
            dmean, lo, hi = block_boot_diff(lb, lc)
            # also R2-style: mean squared error diff CI
            boot_rows.append({"tag": tag, "placebo": placebo,
                              "target": target, "approach": approach,
                              "delta_mse": dmean, "ci_lo": lo, "ci_hi": hi,
                              "mse_B": lb.mean(), "mse_C": lc.mean()})
    boot = pd.DataFrame(boot_rows)
    boot.to_csv(FIG / f"boot_{tag}{suffix}.csv", index=False)
    print(f"=== {tag}{suffix} done ===", flush=True)
    print(res.pivot_table(index=["target", "set", "approach"],
                          values=["r2", "rmse", "mae"]).round(4).to_string(),
          flush=True)
    print(boot.round(6).to_string(), flush=True)
    return res, boot


def c_model_losses(tag, df, dft, tr_v, te_v, target, placebo, kC=None,
                   gmm_store=None):
    """Return test squared-errors for set C, direct + posterior."""
    y = df[target].values.astype(float)
    ytr, yte = y[tr_v], y[te_v]
    cols = SETS["C"]
    X = dft[cols].values
    sc = StandardScaler().fit(X[tr_v])
    Xtr, Xte = sc.transform(X[tr_v]), sc.transform(X[te_v])
    m = Ridge(alpha=RIDGE_ALPHA).fit(Xtr, ytr)
    l2_dir = (yte - m.predict(Xte)) ** 2

    l2_post = None
    if placebo:
        gm = GaussianMixture(n_components=kC, covariance_type="diag",
                             n_init=3, max_iter=300, reg_covar=1e-6,
                             random_state=SEED)
        gm.fit(Xtr)
        Ptr = np.column_stack([gm.predict_proba(Xtr),
                               dft["us_open"].values[tr_v]])
        Pte = np.column_stack([gm.predict_proba(Xte),
                               dft["us_open"].values[te_v]])
    else:
        model, _ = gmm_store[("C", "bic")]
        scaler = gmm_store["scalers"]["C"]
        Ptr = np.column_stack(
            [model.predict_proba(scaler.transform(X[tr_v])),
             dft["us_open"].values[tr_v]])
        Pte = np.column_stack(
            [model.predict_proba(scaler.transform(X[te_v])),
             dft["us_open"].values[te_v]])
    mp = Ridge(alpha=RIDGE_ALPHA).fit(Ptr, ytr)
    l2_post = (yte - mp.predict(Pte)) ** 2
    return {"direct": l2_dir, "posterior": l2_post}


def placebo_run():
    """Compare real Z vs counterparty-scrambled Z (set C only), paired
    block bootstrap on test losses."""
    with open(GMM_PKL, "rb") as f:
        store = pickle.load(f)
    rows = []
    for tag in COIN_TAGS:
        kC = store[tag]["gmm"][("C", "bic")][1]
        gmm_real = {("C", "bic"): store[tag]["gmm"][("C", "bic")],
                    "scalers": store[tag]["scalers"]}
        df_r = analysis_frame(load_features(tag, placebo=False))
        df_p = analysis_frame(load_features(tag, placebo=True))
        allcols = sorted(set(sum(SETS.values(), [])))
        dft_r = transform(df_r, allcols)
        dft_p = transform(df_p, allcols)
        n = len(df_r)
        tr, te = split_idx(n)
        for target in TARGETS:
            y = df_r[target].values.astype(float)
            valid = np.isfinite(y)
            tr_v = tr[valid[tr]]
            te_v = te[valid[te]]
            if target == "fwd_rv_15m" and len(tr_v) > 2:
                tr_v = tr_v[:-2]
            # sanity: same rows for placebo frame
            assert len(df_p) == n
            loss_r = c_model_losses(tag, df_r, dft_r, tr_v, te_v, target,
                                    placebo=False, gmm_store=gmm_real)
            loss_p = c_model_losses(tag, df_p, dft_p, tr_v, te_v, target,
                                    placebo=True, kC=kC)
            for approach in ["direct", "posterior"]:
                lr, lp = loss_r[approach], loss_p[approach]
                dmean, lo, hi = block_boot_diff(lp, lr)  # placebo - real
                rows.append({"tag": tag, "target": target,
                             "approach": approach, "K_C": kC,
                             "mse_real": lr.mean(), "mse_placebo": lp.mean(),
                             "delta_mse(placebo-real)": dmean,
                             "ci_lo": lo, "ci_hi": hi})
        print(f"placebo {tag} done", flush=True)
    compdf = pd.DataFrame(rows)
    compdf.to_csv(FIG / "placebo_compare.csv", index=False)
    print(compdf.round(6).to_string(), flush=True)


def main():
    FIG.mkdir(parents=True, exist_ok=True)
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    if which in ("all", "pred"):
        for tag in COIN_TAGS:
            run_tag(tag)
    if which in ("all", "placebo"):
        placebo_run()


if __name__ == "__main__":
    main()
