"""Verify what the placebo scramble preserves vs destroys.

Compares real vs placebo feature parquets on identical bins: checks
z_nnodes (should be identical), edge-dependent Z cols (should differ),
and reports per-wallet-notional caveat. Writes out/placebo_margin_check.csv.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analysis_common import U_COLS, X_COLS, Z_COLS, load_features
from config import COIN_TAG

NUM_COLS = [c for c in X_COLS + U_COLS
            if pd.api.types.is_numeric_dtype(
                load_features("NVDA", placebo=False)[c])]

WB = Path(__file__).resolve().parent
OUT = WB / "out"
OUT.mkdir(parents=True, exist_ok=True)

rows = []
for tag in COIN_TAG.values():
    r = load_features(tag, placebo=False).sort_values("bin").reset_index(drop=True)
    p = load_features(tag, placebo=True).sort_values("bin").reset_index(drop=True)
    assert len(r) == len(p) and (r.bin == p.bin).all()
    # X/U invariance
    xu_same = all(np.allclose(r[c].fillna(0), p[c].fillna(0))
                  for c in NUM_COLS)
    # Z invariance per column
    zstats = {}
    for c in Z_COLS:
        a, b = r[c].fillna(0).values, p[c].fillna(0).values
        same = np.allclose(a, b)
        zstats[c] = {"identical": bool(same),
                     "mean_abs_diff": float(np.mean(np.abs(a - b))),
                     "corr": float(np.corrcoef(a, b)[0, 1])
                     if a.std() > 0 and b.std() > 0 else np.nan}
    rows.append({"tag": tag, "xu_cols_identical": bool(xu_same),
                 **{f"z_{c}": v["identical"] for c, v in zstats.items()},
                 "z_nnodes_identical": zstats["z_nnodes"]["identical"]})
    det = pd.DataFrame([{"tag": tag, "col": c, **v}
                        for c, v in zstats.items()])
    det.to_csv(OUT / f"placebo_detail_{tag}.csv", index=False)
    print(tag, "xu_identical:", xu_same,
          "| ncols identical:", sum(v["identical"] for v in zstats.values()),
          "/", len(Z_COLS), flush=True)

pd.DataFrame(rows).to_csv(OUT / "placebo_margin_check.csv", index=False)
