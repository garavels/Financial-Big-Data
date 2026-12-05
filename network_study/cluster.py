"""Clustering analysis: feature families + temporal GMM market states.

Per coin:
  1. Hierarchical clustering of features with correlation distance ->
     heatmap + dendrogram; OOS ridge regression of each Z feature on X+U
     to measure redundancy.
  2. Diagonal-covariance Gaussian mixtures (EM) on info sets
     A=X, B=X|U, C=X|U|Z. K in 2..6 selected by train BIC; a common-K fit
     is also produced for comparability. State characteristics, transition
     probabilities, and B-vs-C adjusted Rand index are reported.
"""
import sys
import time
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import scipy.cluster.hierarchy as sch
import scipy.spatial.distance as ssd
from sklearn.mixture import GaussianMixture
from sklearn.preprocessing import StandardScaler

sys.path.insert(0, str(Path(__file__).resolve().parent))
from analysis_common import (SETS, TARGETS, Z_COLS, analysis_frame,
                             load_features, split_idx, transform)
from config import COINS, COIN_TAG, FIG, SEED

K_RANGE = range(2, 7)
COMMON_K = 4


def corr_cluster_heatmap(df_t: pd.DataFrame, cols: list[str], tag: str):
    """Correlation heatmap ordered by average-linkage dendrogram."""
    X = df_t[cols].values
    C = np.corrcoef(X, rowvar=False)
    C = np.nan_to_num(C, nan=0.0)
    D = 1.0 - C
    D = (D + D.T) / 2.0
    np.fill_diagonal(D, 0.0)
    iu = np.triu_indices(D.shape[0], k=1)
    condensed = D[iu]
    Z = sch.linkage(condensed, method="average")
    leaves = sch.leaves_list(Z)
    names = [cols[i] for i in leaves]
    C_ord = C[np.ix_(leaves, leaves)]

    fig = plt.figure(figsize=(11, 8.5))
    gs = fig.add_gridspec(2, 2, height_ratios=[1, 6], width_ratios=[1, 6],
                          hspace=0.02, wspace=0.02)
    ax_d = fig.add_subplot(gs[0, 1])
    sch.dendrogram(Z, ax=ax_d)
    ax_d.set_yticks([])
    ax_d.set_xticks([])
    ax_h = fig.add_subplot(gs[1, 0])
    sch.dendrogram(Z, orientation="right", ax=ax_h)
    ax_h.set_xticks([])
    ax_h.set_yticks([])
    ax_m = fig.add_subplot(gs[1, 1])
    im = ax_m.imshow(C_ord, cmap="RdBu_r", vmin=-1, vmax=1)
    ax_m.set_xticks(range(len(names)))
    ax_m.set_yticks(range(len(names)))
    ax_m.set_xticklabels(names, rotation=90, fontsize=5)
    ax_m.set_yticklabels(names, fontsize=5)
    fig.colorbar(im, ax=ax_m, fraction=0.046, pad=0.02)
    ax_m.set_title(f"{tag}: feature correlation (dendrogram order)")
    fig.savefig(FIG / f"feature_corr_{tag}.png", dpi=150, bbox_inches="tight")
    plt.close(fig)
    return Z, leaves, names


def redundancy_regression(df_t, cols_xu, cols_z, tr, te):
    """Ridge each Z feature on X+U; report out-of-sample R^2."""
    from sklearn.linear_model import Ridge
    res = {}
    Xtr = df_t[cols_xu].values[tr]
    Xte = df_t[cols_xu].values[te]
    sc = StandardScaler().fit(Xtr)
    Xtr_s, Xte_s = sc.transform(Xtr), sc.transform(Xte)
    for z in cols_z:
        ytr = df_t[z].values[tr]
        yte = df_t[z].values[te]
        m = Ridge(alpha=10.0).fit(Xtr_s, ytr)
        pred = m.predict(Xte_s)
        sse = np.sum((yte - pred) ** 2)
        sst = np.sum((yte - yte.mean()) ** 2)
        res[z] = 1 - sse / sst if sst > 0 else np.nan
    return res


def fit_gmm_set(Xtr, Ks=K_RANGE, seed=SEED):
    """Fit diag GMMs for each K; return dict K->model and BICs."""
    models, bics = {}, {}
    for k in Ks:
        g = GaussianMixture(n_components=k, covariance_type="diag",
                            n_init=3, max_iter=300, reg_covar=1e-6,
                            random_state=seed)
        g.fit(Xtr)
        models[k] = g
        bics[k] = g.bic(Xtr)
    return models, bics


def state_table(dfx: pd.DataFrame, labels: np.ndarray,
                feat_cols: list[str], tag: str, setname: str,
                k: int):
    """Mean standardized feature per state + transition matrix."""
    prof = pd.DataFrame(index=range(k), columns=feat_cols, dtype=float)
    counts = np.bincount(labels, minlength=k)
    for j, c in enumerate(feat_cols):
        for s in range(k):
            m = labels == s
            prof.loc[s, c] = dfx[c].values[m].mean() if m.any() else np.nan
    # transition matrix with add-0.5 smoothing
    T = np.full((k, k), 0.5)
    for a, b in zip(labels[:-1], labels[1:]):
        T[a, b] += 1
    T = T / T.sum(axis=1, keepdims=True)
    return prof, T, counts


def plot_states(dfx, labels, prof_z, T, tag, setname, k, bins_per_day=288):
    fig, axes = plt.subplots(3, 1, figsize=(12, 9),
                             gridspec_kw={"height_ratios": [1.2, 1.6, 1]})
    # timeline: show last ~10 days of analysis sample
    show = min(len(labels), bins_per_day * 10)
    t = dfx["bin"].values[-show:]
    lab = labels[-show:]
    axes[0].scatter(np.arange(show), lab, c=lab, cmap="tab10", s=2,
                    marker="|")
    axes[0].set_yticks(range(k))
    axes[0].set_title(f"{tag} set {setname} (K={k}): hard state assignments, "
                      "last 10 days")
    axes[0].set_xlabel("5-min bin")
    # state x feature heatmap (z-scored profile)
    im = axes[1].imshow(prof_z.values, aspect="auto", cmap="RdBu_r",
                        vmin=-2, vmax=2)
    axes[1].set_yticks(range(k))
    axes[1].set_yticklabels([f"S{s}" for s in range(k)])
    axes[1].set_xticks(range(len(prof_z.columns)))
    axes[1].set_xticklabels(prof_z.columns, rotation=90, fontsize=6)
    axes[1].set_title("state feature profile (z-scored means)")
    fig.colorbar(im, ax=axes[1], fraction=0.02, pad=0.01)
    # transition matrix
    im2 = axes[2].imshow(T, cmap="Blues", vmin=0, vmax=1)
    axes[2].set_xticks(range(k)); axes[2].set_yticks(range(k))
    axes[2].set_xlabel("next state"); axes[2].set_ylabel("state")
    for i in range(k):
        for j in range(k):
            axes[2].text(j, i, f"{T[i,j]:.2f}", ha="center", va="center",
                         fontsize=7)
    axes[2].set_title("transition probabilities")
    fig.tight_layout()
    fig.savefig(FIG / f"states_{tag}_{setname}.png", dpi=150,
                bbox_inches="tight")
    plt.close(fig)


def run_coin(tag: str):
    t0 = time.time()
    df = analysis_frame(load_features(tag))
    df_t_all = {}
    # transformed features for all cols used anywhere
    allcols = sorted(set(sum(SETS.values(), [])))
    df_t_all[tag] = transform(df, allcols)
    df_t_all[tag]["bin"] = df["bin"].values

    tr, te = split_idx(len(df))
    print(f"=== {tag}: {len(df)} bins, train {len(tr)}, test {len(te)} ===",
          flush=True)

    results = {"tag": tag}
    gmm_store = {}   # (setname, K) -> (model, labels_all, proba_all)
    bic_table = {}

    # ---------- feature clustering ----------
    cols_all = X_U_Z = SETS["C"]
    Zlink, leaves, names = corr_cluster_heatmap(df_t_all[tag], cols_all, tag)
    red = redundancy_regression(df_t_all[tag], SETS["B"], Z_COLS, tr, te)
    results["redundancy_r2"] = red
    print("  Z~X+U OOS R2:", {k: round(v, 3) for k, v in red.items()},
          flush=True)

    # ---------- temporal GMM ----------
    scalers, gmm_models = {}, {}
    for sname, cols in SETS.items():
        X = df_t_all[tag][cols].values
        sc = StandardScaler().fit(X[tr])
        Xs = sc.transform(X)
        scalers[sname] = sc
        models, bics = fit_gmm_set(Xs[tr])
        bic_table[sname] = bics
        kstar = min(bics, key=bics.get)
        gmm_models[(sname, "bic")] = (models[kstar], kstar)
        # common-K comparison
        models_c, _ = fit_gmm_set(Xs[tr], Ks=[COMMON_K])
        gmm_models[(sname, "common")] = (models_c[COMMON_K], COMMON_K)
        print(f"  set {sname}: BICs "
              f"{ {k: round(v) for k, v in bics.items()} } -> K*={kstar}",
              flush=True)

    # posteriors/labels on full analysis sample
    for sname, cols in SETS.items():
        X = df_t_all[tag][cols].values
        Xs = scalers[sname].transform(X)
        for variant in ["bic", "common"]:
            model, k = gmm_models[(sname, variant)]
            proba = model.predict_proba(Xs)
            labels = proba.argmax(axis=1)
            gmm_store[(sname, variant)] = (proba, labels, k)

    # ---------- state characterization ----------
    state_rows = []
    ari_bc = {}
    for sname in SETS:
        for variant in ["bic", "common"]:
            proba, labels, k = gmm_store[(sname, variant)]
            feat_cols = SETS[sname]
            prof, T, counts = state_table(df_t_all[tag], labels,
                                          feat_cols, tag, sname, k)
            # z-scored profile for plotting (using full-sample mean/std of
            # transformed features)
            mu = df_t_all[tag][feat_cols].mean()
            sd = df_t_all[tag][feat_cols].std().replace(0, 1)
            prof_z = (prof - mu) / sd
            plot_states(df_t_all[tag], labels, prof_z, T, tag,
                        f"{sname}_{variant}", k)
            # raw-scale means for report
            for s in range(k):
                row = {"tag": tag, "set": sname, "variant": variant,
                       "K": k, "state": s, "share": counts[s] / len(labels)}
                for c in feat_cols:
                    row[f"mean_{c}"] = prof.loc[s, c]
                state_rows.append(row)
            # transition summary
            persist = np.trace(T)
            state_rows.append({"tag": tag, "set": sname, "variant": variant,
                               "K": k, "state": -1,
                               "share": np.nan, "mean_persist": persist})
            if sname == "B" and variant == "bic":
                labB = labels.copy()
            if sname == "C" and variant == "bic":
                labC = labels.copy()

    from sklearn.metrics import adjusted_rand_score
    ari_bc[tag] = adjusted_rand_score(labB, labC)

    states_df = pd.DataFrame(state_rows)
    states_df.to_csv(FIG / f"state_means_{tag}.csv", index=False)

    # BIC curves figure
    fig, ax = plt.subplots(figsize=(7, 4.5))
    for sname, cols in SETS.items():
        ks = sorted(bic_table[sname])
        ax.plot(ks, [bic_table[sname][k] for k in ks], "o-",
                label=f"{sname} (K*={min(bic_table[sname], key=bic_table[sname].get)})")
    ax.set_xlabel("components K"); ax.set_ylabel("BIC (train)")
    ax.set_title(f"{tag}: diagonal GMM BIC by info set")
    ax.legend(); fig.tight_layout()
    fig.savefig(FIG / f"bic_{tag}.png", dpi=150, bbox_inches="tight")
    plt.close(fig)

    results["ari_BC"] = ari_bc[tag]
    results["gmm"] = {f"{s}_{v}": k for (s, v), (_, k)
                      in gmm_models.items()}
    print(f"  done {tag} in {time.time()-t0:.0f}s", flush=True)
    return results, gmm_models, scalers


def main():
    FIG.mkdir(parents=True, exist_ok=True)
    all_res = []
    store = {}
    for coin in COINS:
        tag = COIN_TAG[coin]
        res, gm, sc = run_coin(tag)
        all_res.append(res)
        store[tag] = {"gmm": gm, "scalers": sc}
    # save gmm artifacts for predict.py
    import pickle
    with open(FIG / "gmm_store.pkl", "wb") as f:
        pickle.dump(store, f)
    summ = pd.DataFrame([{
        "tag": r["tag"],
        "ari_B_vs_C": r["ari_BC"],
        "K_A": r["gmm"]["A_bic"], "K_B": r["gmm"]["B_bic"],
        "K_C": r["gmm"]["C_bic"],
        "mean_Z_R2_on_XU": np.mean(list(r["redundancy_r2"].values())),
    } for r in all_res])
    summ.to_csv(FIG / "cluster_summary.csv", index=False)
    print(summ.to_string())


if __name__ == "__main__":
    main()
