"""Holdout metrics: equal-name rel MSE + paired moving UTC-day block
bootstrap (primary 3-day; sensitivity 1,5), per-name and leave-one-out.

Positive claim ONLY if improving-direction CI excludes zero.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
OUT = HERE / "out"
N_BOOT = 500
SEED = 7

preds = pd.read_parquet(OUT / "preds_holdout.parquet")
wide = preds.pivot_table(index=["name", "bin", "date"],
                         columns="set", values="pred",
                         aggfunc="first").reset_index()
wide["y"] = preds.groupby(["name", "bin", "date"]).y.first().values


def rel_mse(sub):
    """100*(mse_XPU - mse_XP)/mse_XP ; negative = U helps."""
    ea = ((sub.y - sub.XPU) ** 2).mean()
    eb = ((sub.y - sub.XP) ** 2).mean()
    return 100.0 * (ea - eb) / eb


# ---- per-name point estimates on identical rows ----
per_name = wide.groupby("name").apply(rel_mse, include_groups=False)
per_name.name = "rel_mse_pct"
per_name = per_name.rename("rel_mse_pct").to_frame()
per_name["n_test"] = wide.groupby("name").size()
per_name["n_dates"] = wide.groupby("name")["date"].nunique()

# ---- equal-name pooled point estimate ----
pooled_pt = float(per_name.rel_mse_pct.mean())

# ---- paired moving-block bootstrap over common UTC calendar ----
# per (name,date) sufficient stats for both sets
g = wide.groupby(["name", "date"]).apply(
    lambda d: pd.Series({
        "n": len(d),
        "ea": ((d.y - d.XPU) ** 2).sum(),
        "eb": ((d.y - d.XP) ** 2).sum()}),
    include_groups=False).reset_index()
# truly contiguous calendar: EVERY UTC day in the test window, even
# days where no name produced predictions (missing archive days stay
# inside blocks rather than being skipped over)
all_dates = [d.strftime("%Y-%m-%d") for d in
             pd.date_range("2026-10-12", "2026-11-17")]
observed = set(g.date.unique())
missing_days = [d for d in all_dates if d not in observed]
if missing_days:
    print(f"note: {len(missing_days)} calendar test days have no "
          f"predictions for any name: {missing_days}", flush=True)
names = sorted(g.name.unique())


def boot_stats(block):
    """Resample moving blocks of `block` consecutive calendar days."""
    rng = np.random.default_rng(SEED)
    D = len(all_dates)
    nstarts = max(1, D - block + 1)
    nblocks = int(np.ceil(D / block))      # ~D day-draws total
    out = np.empty(N_BOOT)
    # per-name lookup: date -> (n, ea, eb)
    lut = {nm: {r.date: (r.n, r.ea, r.eb)
                for r in g[g.name == nm].itertuples()}
           for nm in names}
    for i in range(N_BOOT):
        vals = []
        for _ in range(nblocks):
            s = rng.integers(0, nstarts)
            for k in range(block):
                vals.append(all_dates[s + k])
        # equal-name mean of per-name ratios over sampled days
        ratios = []
        for nm in names:
            lu = lut[nm]
            sa = sb = sn = 0.0
            for d in vals:
                if d in lu:
                    n_, ea_, eb_ = lu[d]
                    sn += n_; sa += ea_; sb += eb_
            if sn > 0 and sb > 0:
                ratios.append(100.0 * (sa / sn - sb / sn) / (sb / sn))
        out[i] = np.mean(ratios) if ratios else np.nan
    return out


rows = []
for block in (1, 3, 5):
    st = boot_stats(block)
    lo, hi = np.nanpercentile(st, [2.5, 97.5])
    rows.append({"block_days": block, "pooled_equal_name_pct": pooled_pt,
                 "ci_lo": lo, "ci_hi": hi,
                 "boot_mean": float(np.nanmean(st))})
    print(f"block={block}d: equal-name {pooled_pt:+.3f}% "
          f"CI[{lo:+.3f},{hi:+.3f}]", flush=True)

boot_df = pd.DataFrame(rows)
per_name.to_csv(OUT / "per_name_holdout.csv")
boot_df.to_csv(OUT / "pooled_holdout.csv", index=False)

# ---- leave-one-out ----
loo = []
for nm in names:
    sub = per_name.drop(index=nm)
    loo.append({"dropped": nm,
                "equal_name_pct": float(sub.rel_mse_pct.mean()),
                "n_names": len(sub)})
loo_df = pd.DataFrame(loo)
loo_df.to_csv(OUT / "loo_holdout.csv", index=False)
print("\nper-name rel MSE % (neg = wallet activity helps):")
print(per_name.sort_values("rel_mse_pct").to_string())
print("\nLOO:")
print(loo_df.to_string(index=False))
print(f"\nPOOLED equal-name: {pooled_pt:+.3f}%")
