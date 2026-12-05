"""Power analysis for fresh replication — OLD data only.

Uses workshop_benchmark locked-test predictions (2026-10-12..11-17,
37 days, retrospective) to estimate the day-level sampling variability
of the asset-equal relative MSE contrast, then extrapolates the fixed
test-window length needed to detect a 1% asset-equal MSE reduction.

Estimand per day t: e_t = mean_tag [ (MSE_A,t - MSE_B,t) / MSE_B,t ]
(negative = augmentation helps). Block bootstrap over day blocks;
common days move all names together (preserves cross-asset dependence).
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

WB = Path(__file__).resolve().parents[1] / "workshop_benchmark" / "out"
OUT = Path(__file__).resolve().parent / "out"
N_BOOT = 2000
SEED = 11
TAGS = None  # inferred

preds = pd.read_parquet(WB / "preds_full.parquet")
TAGS = sorted(preds.tag.unique())

# daily per-asset MSE for needed (set,model) combos
COMBOS = {
    "Z_vs_U": ("ridge", "XPZ", "ridge", "XPU"),
    "U_vs_XP": ("ridge", "XPU", "ridge", "XP"),
    "Z_vs_scr": ("ridge", "XPZ", "ridge", "XPZS"),
}


def daily_series(mA, sA, mB, sB):
    """e_t series: asset-equal mean of per-tag daily rel MSE diff."""
    rows = []
    dates = np.sort(preds.date.unique())
    sub = preds[((preds.model == mA) & (preds["set"] == sA)) |
                ((preds.model == mB) & (preds["set"] == sB))]
    for tag in TAGS:
        for d in dates:
            ga = sub[(sub.tag == tag) & (sub.date == d) &
                     (sub.model == mA) & (sub["set"] == sA)]
            gb = sub[(sub.tag == tag) & (sub.date == d) &
                     (sub.model == mB) & (sub["set"] == sB)]
            if len(ga) == 0 or len(gb) == 0:
                continue
            ma = ((ga.y - ga.pred) ** 2).mean()
            mb = ((gb.y - gb.pred) ** 2).mean()
            rows.append({"date": d, "tag": tag, "rel": (ma - mb) / mb})
    dd = pd.DataFrame(rows)
    e = dd.groupby("date").rel.mean()  # asset-equal mean per day
    return e.values


def block_boot_mean(x, L, b, n_boot=N_BOOT, seed=SEED):
    """Distribution of mean over L days via contiguous blocks of size b."""
    rng = np.random.default_rng(seed)
    n = len(x)
    out = np.empty(n_boot)
    for i in range(n_boot):
        seq = []
        while sum(len(s) for s in seq) < L:
            st = rng.integers(0, n)
            seq.append(x[st:st + b])
        out[i] = np.concatenate(seq)[:L].mean()
    return out


def se_for_L(x, L, b):
    boots = block_boot_mean(x, L, b, n_boot=1000)
    return float(np.std(boots)), float(np.percentile(boots, 97.5)
                                     - np.percentile(boots, 2.5)) / 2


report = []
for name, (mA, sA, mB, sB) in COMBOS.items():
    e = daily_series(mA, sA, mB, sB)
    print(f"\n=== {name}: daily effect series n={len(e)} "
          f"mean={e.mean():+.5f} sd={e.std():.5f} ===", flush=True)
    for b in [1, 5, 10]:
        line = {"contrast": name, "block": b, "n_obs": len(e)}
        for L in [7, 14, 21, 30, 45, 60, 90, 120]:
            se, half = se_for_L(e, L, b)
            line[f"L{L}_se"] = se
            line[f"L{L}_halfCI"] = half
        report.append(line)
        print(f" block={b}: " + " | ".join(
            f"L{L}: se={line[f'L{L}_se']*100:.3f}% "
            f"halfCI={line[f'L{L}_halfCI']*100:.3f}%"
            for L in [14, 30, 60, 120]), flush=True)

r = pd.DataFrame(report)
r.to_csv(OUT / "power_curve.csv", index=False)

# required L: smallest L where 95% half-width <= 0.5% (detect 1% w/ margin)
# and <= 1.0% (barely). Interpolate on block=5 (middle sensitivity).
for name in COMBOS:
    for b in [1, 5, 10]:
        sub = r[(r.contrast == name) & (r.block == b)].iloc[0]
        for thr, lbl in [(0.005, "0.5%"), (0.01, "1.0%")]:
            Ls = [7, 14, 21, 30, 45, 60, 90, 120]
            req = None
            for L in Ls:
                if sub[f"L{L}_halfCI"] <= thr:
                    req = L
                    break
            print(f"{name} block={b} thr={lbl}: required L = {req} days",
                  flush=True)
