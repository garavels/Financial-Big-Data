"""Early-period metrics: equal-name rel MSE + paired moving
contiguous UTC-day block bootstrap (3d primary; 1/5 sensitivity),
per-name and LOO. Same estimand for point and interval.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
OUT = HERE / "out_early"
N_BOOT = 500
SEED = 7
CAL_START, CAL_END = "2026-06-01", "2026-06-30"

preds = pd.read_parquet(OUT / "preds_early.parquet")
wide = preds.pivot_table(index=["name", "bin", "date"],
                         columns="set", values="pred",
                         aggfunc="first").reset_index()
wide["y"] = preds.groupby(["name", "bin", "date"]).y.first().values


def rel_mse(sub):
    ea = ((sub.y - sub.XPU) ** 2).mean()
    eb = ((sub.y - sub.XP) ** 2).mean()
    return 100.0 * (ea - eb) / eb


per_name = wide.groupby("name").apply(rel_mse, include_groups=False)
per_name.name = "rel_mse_pct"
per_name = per_name.rename("rel_mse_pct").to_frame()
per_name["n_test"] = wide.groupby("name").size()
per_name["n_dates"] = wide.groupby("name")["date"].nunique()
pooled_pt = float(per_name.rel_mse_pct.mean())

g = wide.groupby(["name", "date"]).apply(
    lambda d: pd.Series({
        "n": len(d),
        "ea": ((d.y - d.XPU) ** 2).sum(),
        "eb": ((d.y - d.XP) ** 2).sum()}),
    include_groups=False).reset_index()
all_dates = [d.strftime("%Y-%m-%d") for d in
             pd.date_range(CAL_START, CAL_END)]
names = sorted(g.name.unique())
common = pd.read_csv(HERE / "common_dates.csv").date.tolist()
print(f"effective common test days: {len(common)} "
      f"({common[0] if common else '-'}.."
      f"{common[-1] if common else '-'})", flush=True)


def boot_stats(block):
    rng = np.random.default_rng(SEED + block)
    D = len(all_dates)
    nstarts = max(1, D - block + 1)
    nblocks = int(np.ceil(D / block))
    starts = rng.integers(0, nstarts, size=(N_BOOT, nblocks))
    offs = np.arange(block)
    draws = (starts[:, :, None] + offs[None, None, :]) \
        .reshape(N_BOOT, -1)
    lut = {nm: {r.date: (r.ea, r.eb)
                for r in g[g.name == nm].itertuples()}
           for nm in names}
    out = np.empty(N_BOOT)
    for i in range(N_BOOT):
        didx = draws[i]
        didx = didx[didx < D]
        ratios = []
        for nm in names:
            lu = lut[nm]
            sa = sb = 0.0
            for j in didx:
                st = lu.get(all_dates[j])
                if st is not None:
                    sa += st[0]
                    sb += st[1]
            if sb > 0:
                ratios.append(100.0 * (sa / sb - 1.0))
        out[i] = np.mean(ratios) if ratios else np.nan
    return out


rows = []
for block in (1, 3, 5):
    st = boot_stats(block)
    lo, hi = np.nanpercentile(st, [2.5, 97.5])
    rows.append({"block_days": block, "pooled_equal_name_pct": pooled_pt,
                 "ci_lo": lo, "ci_hi": hi,
                 "boot_mean": float(np.nanmean(st)),
                 "n_effective_days": len(common)})
    print(f"block={block}d: equal-name {pooled_pt:+.3f}% "
          f"CI[{lo:+.3f},{hi:+.3f}]", flush=True)

boot_df = pd.DataFrame(rows)
per_name.to_csv(OUT / "per_name_early.csv")
boot_df.to_csv(OUT / "pooled_early.csv", index=False)

loo = []
for nm in names:
    sub = per_name.drop(index=nm)
    loo.append({"dropped": nm,
                "equal_name_pct": float(sub.rel_mse_pct.mean()),
                "n_names": len(sub)})
pd.DataFrame(loo).to_csv(OUT / "loo_early.csv", index=False)
print("\nper-name rel MSE % (neg = wallet activity helps):")
print(per_name.sort_values("rel_mse_pct").to_string())
print("\nLOO:")
print(pd.DataFrame(loo).to_string(index=False))
print(f"\nPOOLED equal-name: {pooled_pt:+.3f}%")
