"""Parity gate: native H=15 predictions must reproduce the frozen
15-minute results in ../out/preds_holdout.parquet on identical rows.

Compares per (name, set): row sets (bin), y, pred -> max|d_pred|,
max|d_y|, MSE_XP/XPU. Exit 1 on any mismatch so run_all.sh stops
before metrics are interpreted.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
AN = HERE.parent
TOL = 1e-12


def main():
    old = pd.read_parquet(AN / "out" / "preds_holdout.parquet")
    new = pd.read_parquet(HERE / "preds_native.parquet")
    new15 = new[new.horizon == 15][
        ["name", "set", "bin", "date", "y", "pred"]].copy()

    report = []
    ok_all = True
    for (nm, st), g_old in old.groupby(["name", "set"]):
        g_new = new15[(new15.name == nm) & (new15["set"] == st)]
        key = ["name", "bin"]
        m = g_old.merge(g_new, on=key, suffixes=("_o", "_n"),
                        how="outer", indicator=True)
        n_both = int((m._merge == "both").sum())
        n_old_only = int((m._merge == "left_only").sum())
        n_new_only = int((m._merge == "right_only").sum())
        both = m[m._merge == "both"]
        d_pred = float(np.abs(both.pred_o - both.pred_n).max()) \
            if len(both) else np.nan
        d_y = float(np.abs(both.y_o - both.y_n).max()) \
            if len(both) else np.nan
        mse_o = float(((both.y_o - both.pred_o) ** 2).mean()) \
            if len(both) else np.nan
        mse_n = float(((both.y_n - both.pred_n) ** 2).mean()) \
            if len(both) else np.nan
        ok = (n_old_only == 0 and n_new_only == 0
              and np.isclose(d_pred, 0, atol=TOL)
              and np.isclose(d_y, 0, atol=TOL)
              and np.isclose(mse_o, mse_n, rtol=1e-9))
        ok_all &= ok
        report.append({"name": nm, "set": st, "n_old": len(g_old),
                       "n_new": len(g_new), "n_both": n_both,
                       "old_only": n_old_only, "new_only": n_new_only,
                       "max_d_pred": d_pred, "max_d_y": d_y,
                       "mse_old": mse_o, "mse_new": mse_n,
                       "parity": bool(ok)})
        print(f"{nm} {st}: rows {n_both}/{len(g_old)} "
              f"max|dpred|={d_pred:.2e} max|dy|={d_y:.2e} "
              f"{'OK' if ok else 'MISMATCH'}", flush=True)
    pd.DataFrame(report).to_csv(HERE / "parity_15m.csv", index=False)
    print("PARITY", "PASS" if ok_all else "FAIL", flush=True)
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main())
