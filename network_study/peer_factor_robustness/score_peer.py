"""Score the four-model peer-factor benchmark on frozen fits.

Loads peer_fit_{panel}.pkl (frozen before scoring), builds frames,
fits 8 ridge models per name on identical matched rows (+ native
XP/XPU), writes out/preds_peer_{panel}.parquet + coverage rows.
"""
import pickle
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from peer_lib import (PANELS, TARGET, U_COLS, X_COLS, XP_COLS,  # noqa: E402
                      build_frame, masks_for, ridge_pred, transform)

OUT = HERE / "out"
OUT.mkdir(exist_ok=True)

MODELS_MATCHED = {
    "XP": XP_COLS,
    "XPU": XP_COLS + U_COLS,
    "XPF": XP_COLS + ["peer_f1"],
    "XPFU": XP_COLS + ["peer_f1"] + U_COLS,
    "XPFew": XP_COLS + ["peer_f1_ew"],
    "XPFUew": XP_COLS + ["peer_f1_ew"] + U_COLS,
}
MODELS_NATIVE = {"XP": XP_COLS, "XPU": XP_COLS + U_COLS}
ALL_COLS = sorted(set(sum(MODELS_MATCHED.values(), []) +
                      sum(MODELS_NATIVE.values(), [])))


def run_name(panel, cfg, name, fit, common_dates):
    t0 = time.time()
    usable = usable_map(cfg["usable_csv"]).get(name, set())
    covered = covered_map(cfg["bm_parquet"]).get(f"xyz:{name}", set())
    a = build_frame(cfg["feat_dir"], name, cfg, usable)
    # attach frozen factor series aligned to frame bins
    bins = pd.DatetimeIndex(a.bin)
    a["peer_f1"] = fit["F"].reindex(bins).values
    a["peer_f1_ew"] = fit["FEW"].reindex(bins).values

    y = a[TARGET].values.astype(float)
    fvalid = (a["peer_f1"].notna() & a["peer_f1_ew"].notna()).values
    tr_mask, te_mask, trF, teF = masks_for(
        a, cfg, common_dates, covered, fvalid=fvalid)

    mats = transform(a, ALL_COLS)
    rows = []
    cov = dict(panel=panel, name=name,
               n_train_native=int(tr_mask.sum()),
               n_test_native=int(te_mask.sum()),
               n_train_matched=int(trF.sum()),
               n_test_matched=int(teF.sum()),
               train_last_native=str(a.bin.values[np.where(tr_mask)[0][-1]])
               if tr_mask.any() else None,
               test_first=str(a.bin.values[np.where(te_mask)[0][0]])
               if te_mask.any() else None,
               test_last=str(a.bin.values[np.where(te_mask)[0][-1]])
               if te_mask.any() else None,
               n_dropped_F_train=int((tr_mask & ~fvalid).sum()),
               n_dropped_F_test=int((te_mask & ~fvalid).sum()))

    def emit(model, cols, tr_idx, te_idx, sample):
        Xall = mats[cols].values.astype(float)
        ptr = ridge_pred(Xall[tr_idx], y[tr_idx], Xall[te_idx])
        rows.append(pd.DataFrame({
            "name": name, "model": model, "sample": sample,
            "bin": a.bin.values[te_idx], "date": a.date.values[te_idx],
            "y": y[te_idx], "pred": ptr}))

    trN, teN = np.where(tr_mask)[0], np.where(te_mask)[0]
    trM, teM = np.where(trF)[0], np.where(teF)[0]
    for mname, cols in MODELS_NATIVE.items():
        emit(mname, cols, trN, teN, "native")
    for mname, cols in MODELS_MATCHED.items():
        emit(mname, cols, trM, teM, "matched")
    print(f"  {name}: nat tr/te={len(trN)}/{len(teN)} "
          f"matched={len(trM)}/{len(teM)} ({time.time()-t0:.0f}s)",
          flush=True)
    return rows, cov


def usable_map(csv_path):
    ud = pd.read_csv(csv_path)
    return {nm: set(g.date) for nm, g in ud.groupby("name")}


def covered_map(bm_path):
    bm = pd.read_parquet(bm_path)
    bm["minute"] = pd.to_datetime(bm.minute, utc=True)
    return {coin: set(g.minute) for coin, g in bm.groupby("coin")}


def main():
    only = sys.argv[1] if len(sys.argv) > 1 else None
    for panel, cfg in PANELS.items():
        if only and panel != only:
            continue
        pkl = HERE / f"peer_fit_{panel}.pkl"
        if not pkl.exists():
            print(f"{panel}: run freeze_peer.py first", flush=True)
            continue
        with open(pkl, "rb") as fh:
            fitrec = pickle.load(fh)
        fits, common_dates = fitrec["fits"], fitrec["common_dates"]
        common_str = [d.strftime("%Y-%m-%d") for d in common_dates]
        print(f"=== {panel}: {len(fits)} names, "
              f"{len(common_dates)} common dates ===", flush=True)
        all_rows, covs = [], []
        for name in cfg["names"]:
            if name not in fits:
                continue
            rows, cov = run_name(panel, cfg, name, fits[name],
                                 common_str)
            all_rows += rows
            covs.append(cov)
        preds = pd.concat(all_rows, ignore_index=True)
        preds.to_parquet(OUT / f"preds_peer_{panel}.parquet",
                         index=False)
        pd.DataFrame(covs).to_csv(
            OUT / f"coverage_score_{panel}.csv", index=False)
        print(f"{panel}: wrote {len(preds)} pred rows", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
