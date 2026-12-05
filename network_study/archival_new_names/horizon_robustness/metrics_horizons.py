"""Horizon metrics: equal-name rel MSE per horizon, paired moving
UTC-day block bootstrap (1/3/5d; 3d primary), LOO, secondary
cross-horizon diffs. SAME bootstrap draws across horizons/samples
(seed 7) -> pointwise-comparable CIs. No horizon picking.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
N_BOOT = 500
SEED = 7
HORIZONS = [5, 15, 30, 60]
CAL_START, CAL_END = "2026-10-12", "2026-11-17"
BLOCKS = (1, 3, 5)
PRIMARY_BLOCK = 3


def load_preds(fname):
    p = pd.read_parquet(HERE / fname)
    wide = p.pivot_table(index=["name", "bin", "date", "horizon"],
                         columns="set", values="pred",
                         aggfunc="first").reset_index()
    wide["y"] = p.groupby(["name", "bin", "date", "horizon"]).y.first() \
        .values
    return wide


def daily_stats(wide_h):
    """per (name,date): n, sa=sum(y-XPU)^2, sb=sum(y-XP)^2."""
    return wide_h.groupby(["name", "date"]).apply(
        lambda d: pd.Series({
            "n": len(d),
            "sa": ((d.y - d.XPU) ** 2).sum(),
            "sb": ((d.y - d.XP) ** 2).sum()}),
        include_groups=False).reset_index()


def point_estimates(wide_h):
    """per-name rel MSE% + equal-name mean on identical rows."""
    per = wide_h.groupby("name").apply(
        lambda d: 100.0 * (((d.y - d.XPU) ** 2).mean()
                           - ((d.y - d.XP) ** 2).mean())
        / ((d.y - d.XP) ** 2).mean(),
        include_groups=False)
    per.name = "rel_mse_pct"
    per = per.to_frame()
    per["n_test"] = wide_h.groupby("name").size()
    per["n_dates"] = wide_h.groupby("name")["date"].nunique()
    return per, float(per.rel_mse_pct.mean())


def make_draws(all_dates, block, n_boot=N_BOOT, seed=SEED):
    """Common block-start draws -> list of day-index arrays."""
    rng = np.random.default_rng(seed + block)  # per-block streams
    D = len(all_dates)
    nstarts = D - block + 1
    nblocks = int(np.ceil(D / block))
    starts = rng.integers(0, nstarts, size=(n_boot, nblocks))
    offs = np.arange(block)
    return (starts[:, :, None] + offs[None, None, :]) \
        .reshape(n_boot, -1)


def boot_ci(g, names, all_dates, draws_idx):
    """Equal-name rel MSE% CI from shared day-index draws."""
    lut = {nm: {r.date: (r.sa, r.sb)
                for r in g[g.name == nm].itertuples()}
           for nm in names}
    D = len(all_dates)
    out = np.empty(len(draws_idx))
    for i, didx in enumerate(draws_idx):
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
                ratios.append(100.0 * (sa - sb) / sb)
        out[i] = np.mean(ratios) if ratios else np.nan
    return out


def main():
    frames = {"native": load_preds("preds_native.parquet"),
              "matched": load_preds("preds_matched.parquet")}
    all_dates = [d.strftime("%Y-%m-%d") for d in
                 pd.date_range(CAL_START, CAL_END)]
    observed = set()
    for w in frames.values():
        observed |= set(w.date.unique())
    missing = [d for d in all_dates if d not in observed]
    if missing:
        print(f"note: {len(missing)} calendar days have no preds: "
              f"{missing}", flush=True)

    draws = {b: make_draws(all_dates, b) for b in BLOCKS}

    summary_rows, per_rows, loo_rows, boot_rows = [], [], [], []
    boot_stats_store = {}   # (sample,horizon,block) -> array

    for sample, wide in frames.items():
        for h in HORIZONS:
            wh = wide[wide.horizon == h]
            g = daily_stats(wh)
            names = sorted(g.name.unique())
            per, pooled_pt = point_estimates(wh)
            for nm, r in per.iterrows():
                per_rows.append({"sample": sample, "horizon": h,
                                 "name": nm,
                                 "rel_mse_pct": r.rel_mse_pct,
                                 "n_test": int(r.n_test),
                                 "n_dates": int(r.n_dates)})
            for b in BLOCKS:
                st = boot_ci(g, names, all_dates, draws[b])
                boot_stats_store[(sample, h, b)] = st
                lo, hi = np.nanpercentile(st, [2.5, 97.5])
                boot_rows.append({
                    "sample": sample, "horizon": h, "block_days": b,
                    "point": pooled_pt, "ci_lo": lo, "ci_hi": hi,
                    "boot_mean": float(np.nanmean(st))})
                summary_rows.append({
                    "sample": sample, "horizon": h, "block_days": b,
                    "stat": "equal_name_rel_mse_pct",
                    "point": pooled_pt, "ci_lo": lo, "ci_hi": hi})
            # LOO
            for nm in names:
                sub = per.drop(index=nm)
                loo_rows.append({"sample": sample, "horizon": h,
                                 "dropped": nm,
                                 "equal_name_pct":
                                     float(sub.rel_mse_pct.mean()),
                                 "n_names": len(sub)})
            print(f"{sample} H={h}: equal-name {pooled_pt:+.3f}%",
                  flush=True)

    # secondary: cross-horizon diffs vs H=15, same draws (pointwise)
    diff_rows = []
    for sample in frames:
        for b in BLOCKS:
            ref = boot_stats_store[(sample, 15, b)]
            for h in HORIZONS:
                if h == 15:
                    continue
                d = boot_stats_store[(sample, h, b)] - ref
                lo, hi = np.nanpercentile(d, [2.5, 97.5])
                diff_rows.append({
                    "sample": sample, "block_days": b,
                    "contrast": f"H{h}_minus_H15",
                    "point_diff": float(np.nanmean(d)),
                    "ci_lo": lo, "ci_hi": hi,
                    "note": "secondary; same draws as marginals"})

    summ = pd.DataFrame(summary_rows)
    summ.to_csv(HERE / "summary_horizons.csv", index=False)
    pd.DataFrame(per_rows).to_csv(HERE / "per_name_horizons.csv",
                                  index=False)
    pd.DataFrame(boot_rows).to_csv(HERE / "bootstrap_horizons.csv",
                                   index=False)
    pd.DataFrame(loo_rows).to_csv(HERE / "loo_horizons.csv",
                                  index=False)
    pd.DataFrame(diff_rows).to_csv(HERE / "horizon_diffs.csv",
                                   index=False)

    piv = summ.pivot_table(index=["sample", "horizon"],
                           columns="block_days", values="point")
    print("\nPOINT equal-name rel MSE % (neg = U helps):")
    print(piv.to_string())
    print("\n3-day CIs:")
    s3 = summ[summ.block_days == PRIMARY_BLOCK]
    print(s3[["sample", "horizon", "point", "ci_lo", "ci_hi"]]
          .to_string(index=False))
    print("\nLOO range per horizon:")
    loo = pd.DataFrame(loo_rows)
    print(loo.groupby(["sample", "horizon"]).equal_name_pct
          .agg(["min", "max"]).to_string())
    return 0


if __name__ == "__main__":
    sys.exit(main())
