"""Metrics for peer-factor robustness: contrasts + synchronized
contiguous UTC-day block bootstrap + LOO + native-vs-matched.

Contrasts (matched rows): A=XPU vs XP, B=XPFU vs XPF, C=XPF vs XP,
D=B-A (pp). EW sensitivity: B_ew, C_ew, D_ew. Native check: A_native.
Sign: relMSE = 100*(MSE_m1/MSE_m0 - 1); negative = m1 better.
Bootstrap draws are generated ONCE per block length per panel and
reused for every contrast -> synchronized/paired comparisons.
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
    "A_U_vs_base": ("XPU", "XP", "matched"),
    "B_U_vs_baseF": ("XPFU", "XPF", "matched"),
    "C_F_vs_base": ("XPF", "XP", "matched"),
    "B_ew": ("XPFUew", "XPFew", "matched"),
    "C_ew": ("XPFew", "XP", "matched"),
    "A_native": ("XPU", "XP", "native"),
}
D_PAIRS = {"D_gain_diff_pp": ("XPFU", "XPF", "XPU", "XP"),
           "D_gain_diff_pp_ew": ("XPFUew", "XPFew", "XPU", "XP")}


def se_table(preds, sample):
    d = preds[preds["sample"] == sample].copy()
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
    offs = np.arange(L)
    idx = (starts[:, :, None] + offs[None, None, :]) % n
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
    a1 = S1[:, draws].sum(axis=2).T      # B x names
    a0 = S0[:, draws].sum(axis=2).T
    with np.errstate(divide="ignore", invalid="ignore"):
        r = np.where(a0 > 0, 100.0 * (a1 / a0 - 1.0), np.nan)
    return np.nanmean(r, axis=1)


def loo(g, m1, m0):
    rel = per_name_rel(g, m1, m0)
    return {f"drop_{n}": float(rel.drop(n).mean()) for n in rel.index}


def run_panel(panel):
    rng = np.random.default_rng(7)
    preds = pd.read_parquet(OUT / f"preds_peer_{panel}.parquet")
    cd = pd.read_csv(HERE / f"common_dates_{panel}.csv")
    calendar = pd.DatetimeIndex(pd.to_datetime(cd.date, utc=True))
    tabs = {"matched": se_table(preds, "matched"),
            "native": se_table(preds, "native")}
    draws_by_L = {L: block_draws(len(calendar), L, B, rng)
                  for L in BLOCKS}
    # precompute se matrices for every (sample, contrast) once
    smat = {}
    for sample, g in tabs.items():
        models = set(g.columns)
        for m1 in models:
            for m0 in models:
                if m1 != m0:
                    smat[(sample, m1, m0)] = se_matrices(
                        g, m1, m0, calendar)

    rows, per_name_rows, loo_rows = [], [], []
    point_stats = {}
    boot_stats_cache = {}

    def bstat(sample, m1, m0, L):
        key = (sample, m1, m0, L)
        if key not in boot_stats_cache:
            S1, S0 = smat[(sample, m1, m0)]
            boot_stats_cache[key] = boot_stats(S1, S0,
                                               draws_by_L[L])
        return boot_stats_cache[key]

    for cname, (m1, m0, sample) in CONTRASTS.items():
        g = tabs[sample]
        rel = per_name_rel(g, m1, m0)
        point_stats[cname] = float(rel.mean())
        for n, v in rel.items():
            per_name_rows.append(dict(panel=panel, contrast=cname,
                                      name=n, rel_mse=v))
        for L in BLOCKS:
            st = bstat(sample, m1, m0, L)
            rows.append(dict(panel=panel, contrast=cname, block=L,
                             point=point_stats[cname],
                             ci_lo=float(np.percentile(st, 2.5)),
                             ci_hi=float(np.percentile(st, 97.5)),
                             n_names=int(rel.notna().sum()),
                             n_days=len(calendar)))
        for k, v in loo(g, m1, m0).items():
            loo_rows.append(dict(panel=panel, contrast=cname,
                                 name=k, rel_mse=v))

    for tag, (t1, c1, t2, c2) in D_PAIRS.items():
        g = tabs["matched"]
        pointD = float(per_name_rel(g, t1, c1).mean() -
                       per_name_rel(g, t2, c2).mean())
        for L in BLOCKS:
            d = bstat("matched", t1, c1, L) - \
                bstat("matched", t2, c2, L)
            rows.append(dict(panel=panel, contrast=tag, block=L,
                             point=pointD,
                             ci_lo=float(np.percentile(d, 2.5)),
                             ci_hi=float(np.percentile(d, 97.5)),
                             n_names=int(per_name_rel(g, t1, c1)
                                         .notna().sum()),
                             n_days=len(calendar)))

    pd.DataFrame(rows).to_csv(OUT / f"metrics_peer_{panel}.csv",
                              index=False)
    pd.DataFrame(per_name_rows).to_csv(
        OUT / f"per_name_peer_{panel}.csv", index=False)
    pd.DataFrame(loo_rows).to_csv(OUT / f"loo_peer_{panel}.csv",
                                  index=False)
    pd.DataFrame([dict(panel=panel, A_native=point_stats["A_native"],
                       A_matched=point_stats["A_U_vs_base"],
                       diff=point_stats["A_U_vs_base"] -
                       point_stats["A_native"])]).to_csv(
        OUT / f"nat_vs_matched_{panel}.csv", index=False)
    print(f"{panel} done", flush=True)


def main():
    panels = sys.argv[1:] or ["june15", "oct17", "oct9"]
    for p in panels:
        run_panel(p)
    return 0


if __name__ == "__main__":
    sys.exit(main())
