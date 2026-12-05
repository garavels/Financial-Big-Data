"""Metrics for boosted-wallet benchmark: contrasts + synchronized
contiguous UTC-day block bootstrap + LOO. All rows matched.
relMSE(m1 vs m0)=100*(MSE_m1/MSE_m0-1); negative = m1 better.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
OUT = HERE / "out"
B = 2000
BLOCKS = [1, 3, 5]

CONTRASTS = {
    "T_vs_R": ("T", "R"),        # tree vs ridge, no U
    "TU_vs_T": ("TU", "T"),      # PRIMARY: U in tree
    "RU_vs_R": ("RU", "R"),      # U under ridge (ref)
    "TU_vs_RU": ("TU", "RU"),    # tree+U vs ridge+U
}


def se_table(preds):
    d = preds.copy()
    d["date"] = pd.to_datetime(d["date"], utc=True)
    d["se"] = (d.y - d.pred) ** 2
    return d.groupby(["name", "date", "model"]).se.sum() \
            .unstack("model")


def per_name_rel(g, m1, m0):
    out = {}
    for name, sub in g.groupby(level="name"):
        s1, s0 = sub[m1].sum(), sub[m0].sum()
        out[name] = 100.0 * (s1 / s0 - 1.0) if s0 > 0 else np.nan
    return pd.Series(out)


def block_draws(n, L, B, rng):
    nblocks = int(np.ceil(n / L))
    starts = rng.integers(0, n, size=(B, nblocks))
    idx = (starts[:, :, None] + np.arange(L)[None, None, :]) % n
    return idx.reshape(B, -1)[:, :n]


def se_matrices(g, m1, m0, calendar):
    names = list(dict.fromkeys(g.index.get_level_values("name")))
    S1 = np.zeros((len(names), len(calendar)))
    S0 = np.zeros_like(S1)
    for i, name in enumerate(names):
        sub = g.xs(name, level="name")
        S1[i] = sub[m1].reindex(calendar).fillna(0.0).values
        S0[i] = sub[m0].reindex(calendar).fillna(0.0).values
    return S1, S0


def boot_stats(S1, S0, draws):
    a1 = S1[:, draws].sum(axis=2).T
    a0 = S0[:, draws].sum(axis=2).T
    with np.errstate(divide="ignore", invalid="ignore"):
        r = np.where(a0 > 0, 100.0 * (a1 / a0 - 1.0), np.nan)
    return np.nanmean(r, axis=1)


def loo(g, m1, m0):
    rel = per_name_rel(g, m1, m0)
    return {f"drop_{n}": float(rel.drop(n).mean()) for n in rel.index}


def run_panel(panel):
    rng = np.random.default_rng(7)
    preds = pd.read_parquet(OUT / f"preds_tree_{panel}.parquet")
    cd = pd.read_csv(HERE.parent /
                     "peer_factor_robustness" /
                     f"common_dates_{panel}.csv")
    calendar = pd.DatetimeIndex(pd.to_datetime(cd.date, utc=True))
    g = se_table(preds)
    draws_by_L = {L: block_draws(len(calendar), L, B, rng)
                  for L in BLOCKS}
    smat = {}
    for m1 in g.columns:
        for m0 in g.columns:
            if m1 != m0:
                smat[(m1, m0)] = se_matrices(g, m1, m0, calendar)

    def bstat(m1, m0, L):
        S1, S0 = smat[(m1, m0)]
        return boot_stats(S1, S0, draws_by_L[L])

    rows, per_name_rows, loo_rows = [], [], []
    for cname, (m1, m0) in CONTRASTS.items():
        rel = per_name_rel(g, m1, m0)
        point = float(rel.mean())
        for n, v in rel.items():
            per_name_rows.append(dict(panel=panel, contrast=cname,
                                      name=n, rel_mse=v))
        for L in BLOCKS:
            st = bstat(m1, m0, L)
            rows.append(dict(panel=panel, contrast=cname, block=L,
                             point=point,
                             ci_lo=float(np.percentile(st, 2.5)),
                             ci_hi=float(np.percentile(st, 97.5)),
                             n_names=int(rel.notna().sum()),
                             n_days=len(calendar)))
        for k, v in loo(g, m1, m0).items():
            loo_rows.append(dict(panel=panel, contrast=cname,
                                 name=k, rel_mse=v))
    pd.DataFrame(rows).to_csv(OUT / f"metrics_tree_{panel}.csv",
                              index=False)
    pd.DataFrame(per_name_rows).to_csv(
        OUT / f"per_name_tree_{panel}.csv", index=False)
    pd.DataFrame(loo_rows).to_csv(OUT / f"loo_tree_{panel}.csv",
                                  index=False)
    print(f"{panel} metrics done", flush=True)


def main():
    panels = sys.argv[1:] or ["june15", "oct17", "oct9"]
    for p in panels:
        run_panel(p)
    return 0


if __name__ == "__main__":
    sys.exit(main())
