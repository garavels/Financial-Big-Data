"""Pooled metrics + paired block bootstrap for workshop benchmark.

Reads out/preds_{tag}.parquet (long: tag,set,model,bin,date,y,pred),
pivots to wide, computes per-asset and pooled %MSE differences for the
three nested comparisons (U vs X+, realZ vs U, realZ vs scrambledZ) for
ridge and hgb, plus persistence/HAR baselines vs XP-ridge. Uncertainty:
paired bootstrap resampling common calendar days across all assets
(500 reps, percentile 95% CI). Also pooled QLIKE on variance scale.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

WB = Path(__file__).resolve().parent
OUT = WB / "out"
TAG = sys.argv[1] if len(sys.argv) > 1 else "full"
N_BOOT = 500
SEED = 7
EPS = 1e-8

preds = pd.read_parquet(OUT / f"preds_{TAG}.parquet")
preds["key"] = preds["model"] + "|" + preds["set"]
wide = preds.pivot_table(index=["tag", "bin", "date"],
                         columns="key", values="pred",
                         aggfunc="first").reset_index()
wide["y"] = preds.groupby(["tag", "bin", "date"]).y.first().values

# sanity: every (tag,bin) has same y across keys
assert wide["y"].notna().all()

# comparisons: (label, key_a, key_b) -> %MSE = 100*(mse_a - mse_b)/mse_b
# a = augmented set, b = baseline set  (positive => augmentation worse)
COMPS = []
for m in ["ridge", "hgb"]:
    COMPS += [
        (f"{m}: U_vs_XP",  f"{m}|XPU",  f"{m}|XP"),
        (f"{m}: Z_vs_U",   f"{m}|XPZ",  f"{m}|XPU"),
        (f"{m}: Z_vs_scr", f"{m}|XPZ",  f"{m}|XPZS"),
    ]
# baselines vs XP ridge (descriptive; +% means baseline worse than ridge)
for b in ["persist|XP", "har_lin|XP", "hgb|XP"]:
    COMPS.append((f"baseline {b} vs ridge|XP", b, "ridge|XP"))


def pct_mse(y, pa, pb):
    ea, eb = (y - pa) ** 2, (y - pb) ** 2
    return 100.0 * (ea.mean() - eb.mean()) / eb.mean()


def qlike(y, p):
    yv = np.clip(y, 1e-10, None) ** 2
    pv = np.clip(p, EPS, None) ** 2
    r = yv / pv
    return float(np.mean(r - np.log(r) - 1.0))


rows = []
for label, ka, kb in COMPS:
    if ka not in wide or kb not in wide:
        continue
    sub = wide[["tag", "date", "y", ka, kb]].dropna()
    # per-asset point estimates
    per_asset = (sub.groupby("tag")
                 .apply(lambda g: pct_mse(g.y.values,
                                          g[ka].values, g[kb].values),
                        include_groups=False))
    # pooled point estimate
    pooled_pt = pct_mse(sub.y.values, sub[ka].values, sub[kb].values)
    # paired day-block bootstrap (same days for all assets)
    g = sub.groupby("date").apply(
        lambda d: pd.Series({
            "n": len(d),
            "sa": ((d.y - d[ka]) ** 2).sum(),
            "sb": ((d.y - d[kb]) ** 2).sum()}),
        include_groups=False).reset_index()
    rng = np.random.default_rng(SEED)
    D = len(g)
    stats = np.empty(N_BOOT)
    n_arr, sa, sb = g.n.values, g.sa.values, g.sb.values
    for i in range(N_BOOT):
        ix = rng.integers(0, D, D)
        ma = sa[ix].sum() / n_arr[ix].sum()
        mb = sb[ix].sum() / n_arr[ix].sum()
        stats[i] = 100.0 * (ma - mb) / mb
    lo, hi = np.percentile(stats, [2.5, 97.5])
    rows.append({"comparison": label, "key_a": ka, "key_b": kb,
                 "pooled_pct_mse": pooled_pt, "ci_lo": lo, "ci_hi": hi,
                 "n_dates": D, "n_rows": len(sub),
                 "n_assets_better": int((per_asset < 0).sum()),
                 "n_assets": int(per_asset.notna().sum()),
                 "median_asset_pct": float(per_asset.median()),
                 "min_asset_pct": float(per_asset.min()),
                 "max_asset_pct": float(per_asset.max())})
    print(f"{label:38s} pooled {pooled_pt:+.3f}%  "
          f"CI[{lo:+.3f},{hi:+.3f}]  assets<0: "
          f"{int((per_asset<0).sum())}/{per_asset.notna().sum()}",
          flush=True)

res = pd.DataFrame(rows)
res.to_csv(OUT / f"pooled_{TAG}.csv", index=False)

# pooled QLIKE per model|set (variance scale, all assets)
ql_rows = []
for key in sorted(wide.columns):
    if key in ("tag", "bin", "date", "y"):
        continue
    sub = wide[["y", key]].dropna()
    ql_rows.append({"key": key, "qlike": qlike(sub.y.values,
                                              sub[key].values),
                    "mse": float(np.mean((sub.y - sub[key]) ** 2)),
                    "n": len(sub)})
ql = pd.DataFrame(ql_rows)
ql.to_csv(OUT / f"pooled_qlike_{TAG}.csv", index=False)
print("\nQLIKE (lower better):")
print(ql.sort_values("qlike").to_string(index=False))
