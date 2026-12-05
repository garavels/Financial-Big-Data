"""Pilot analysis: frozen-protocol metrics on holdout predictions.

Primary: asset-equal relative MSE change C vs B (ridge, selected family)
with paired 95% interval from resampling common trading-day blocks
across names. Block-length sensitivity 1d vs 5d. Secondary: B vs A,
pooled MSE, per-name, leave-one-name-out, HAR/persistence baselines.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

WB = Path(__file__).resolve().parent
OUT = WB / "out"
N_BOOT = 1000
SEED = 7
TAGS = ["NVDA", "TSLA", "GOOGL"]

res = pd.read_parquet(OUT / "holdout_preds.parquet")
# sanity: identical rows across sets within tag
cnt = res.groupby(["tag", "set"]).size().unstack()
assert (cnt.nunique(axis=1) == 1).all(), cnt

# per-(tag,date,set) sufficient stats
stats = (res.groupby(["tag", "date", "set"])
         .apply(lambda g: pd.Series({
             "n": len(g), "sse": ((g.y - g.pred) ** 2).sum()}),
            include_groups=False).reset_index())


def asset_mses(day_ix, setname):
    """MSE per tag given row indices into stats (per set)."""
    out = {}
    for tag in TAGS:
        s = stats[(stats.tag == tag) & (stats["set"] == setname)]
        # align s to day order of stats index — rebuild via date mask
        dates = np.sort(stats.date.unique())
        # map: use positional index over unique dates
        out[tag] = s.set_index("date")
    return out


def mse_table(setname, date_subset):
    """Return {tag: mse} over rows whose date in date_subset (with
    multiplicity handled by caller passing repeated dates)."""
    res_d = {}
    for tag in TAGS:
        g = res[(res.tag == tag) & (res["set"] == setname)
                & res.date.isin(date_subset)]
        # isin loses multiplicity; handle via merge on counts
        res_d[tag] = g
    return res_d


def boot_rel(setA, setB, block=1, n_boot=N_BOOT, seed=SEED):
    """Paired bootstrap of asset-equal rel MSE (A vs B).
    Resample contiguous day-blocks; all tags' rows for a day move
    together. Returns (point, lo, hi, per_asset_point)."""
    dates = np.sort(res.date.unique())
    # blocks of `block` consecutive test days
    blocks = [dates[i:i + block] for i in range(0, len(dates), block)]
    # per (tag, date) -> (n, sseA, sseB)
    cells = {}
    for tag in TAGS:
        for d in dates:
            ga = res[(res.tag == tag) & (res["set"] == setA)
                     & (res.date == d)]
            gb = res[(res.tag == tag) & (res["set"] == setB)
                     & (res.date == d)]
            cells[(tag, d)] = (len(ga),
                               ((ga.y - ga.pred) ** 2).sum(),
                               ((gb.y - gb.pred) ** 2).sum())
    # point estimate (all days, equal weight per asset)
    def rel_for(day_list):
        rels = []
        for tag in TAGS:
            na = sum(cells[(tag, d)][0] for d in day_list)
            sa = sum(cells[(tag, d)][1] for d in day_list)
            sb = sum(cells[(tag, d)][2] for d in day_list)
            rels.append((sa / na - sb / na) / (sb / na))
        return float(np.mean(rels))
    point = rel_for(dates)
    per_asset = []
    for tag in TAGS:
        na = sum(cells[(tag, d)][0] for d in dates)
        sa = sum(cells[(tag, d)][1] for d in dates)
        sb = sum(cells[(tag, d)][2] for d in dates)
        per_asset.append((sa - sb) / sb)
    rng = np.random.default_rng(seed)
    stats_boot = np.empty(n_boot)
    B = len(blocks)
    for i in range(n_boot):
        pick = rng.integers(0, B, B)
        day_list = [d for b in pick for d in blocks[b]]
        stats_boot[i] = rel_for(day_list)
    lo, hi = np.percentile(stats_boot, [2.5, 97.5])
    return point, lo, hi, per_asset, len(dates), B


rows = []
# PRIMARY: C vs B (same family ridge per protocol)
for label, sa, sb in [("C_vs_B", "C", "B"), ("B_vs_A", "B", "A"),
                      ("C_vs_A", "C", "A")]:
    for block in [1, 5]:
        pt, lo, hi, pa, nd, nb = boot_rel(sa, sb, block=block)
        rows.append({"comparison": label, "block": block,
                     "rel_mse": pt, "ci_lo": lo, "ci_hi": hi,
                     "n_test_days": nd, "n_blocks": nb,
                     "per_asset": str([round(x, 5) for x in pa])})
        print(f"{label} block={block}: {pt:+.4%} "
              f"[{lo:+.4%},{hi:+.4%}] days={nd} blocks={nb} "
              f"per-asset={[round(x,4) for x in pa]}", flush=True)

# pooled MSE (row-weighted, descriptive)
for s in ["A", "B", "C", "HAR", "PERSIST"]:
    g = res[res["set"] == s]
    mse = ((g.y - g.pred) ** 2).mean()
    print(f"pooled MSE {s}: {mse:.4e}", flush=True)
    rows.append({"comparison": f"pooled_MSE_{s}", "block": 0,
                 "rel_mse": mse, "ci_lo": np.nan, "ci_hi": np.nan,
                 "n_test_days": 0, "n_blocks": 0, "per_asset": ""})

# per-name MSE table
pm = res.groupby(["tag", "set"]).apply(
    lambda g: ((g.y - g.pred) ** 2).mean(),
    include_groups=False).unstack()
pm.to_csv(OUT / "per_asset_mse.csv")
print(pm.to_string(), flush=True)

# leave-one-name-out for C_vs_B
loo = []
for drop in TAGS:
    keep = [t for t in TAGS if t != drop]
    rels = []
    for tag in keep:
        gC = res[(res.tag == tag) & (res["set"] == "C")]
        gB = res[(res.tag == tag) & (res["set"] == "B")]
        mc = ((gC.y - gC.pred) ** 2).mean()
        mb = ((gB.y - gB.pred) ** 2).mean()
        rels.append((mc - mb) / mb)
    loo.append({"drop": drop, "mean_rel": float(np.mean(rels))})
    print("LOO drop", drop, f"{np.mean(rels):+.4%}", flush=True)
pd.DataFrame(loo).to_csv(OUT / "loo.csv", index=False)

pd.DataFrame(rows).to_csv(OUT / "primary_results.csv", index=False)
print("saved", flush=True)
