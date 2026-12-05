"""Boosted-wallet benchmark driver (protocol_tree.md).

Pass 1: tune trees on pre-validation rows (peer PCA refit pre-val),
select per panel/variant by equal-name val MSE.
Pass 2: final fits on all matched pretest rows (full-pretest PCA =
peer_fit pkl), predict locked matched test rows.
Deadline-aware: stops gracefully ~8min, writes partial outputs.
"""
import os
import pickle
import sys
import time
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "4")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "4")
os.environ.setdefault("MKL_NUM_THREADS", "4")
os.environ.setdefault("NUMEXPR_NUM_THREADS", "4")

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
PEER = HERE.parent / "peer_factor_robustness"
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(PEER))
from peer_lib import (PANELS, TARGET, U_COLS, fit_peer_factors,  # noqa: E402
                      factor_series, masks_for, rv_panel, transform)
from tree_lib import (ALL_COLS, BASE_COLS, GRID, U_COLS_FULL,  # noqa: E402
                      VAL_START, ridge_fit_pred, tree_model)

OUT = HERE / "out"
OUT.mkdir(exist_ok=True)
T0 = time.time()
DEADLINE = T0 + 460.0          # ~8 min hard cap
PURGE_MIN = 20                 # bin <= val_start-20m  (bin_end+15m<=val)


def usable_map(csv_path):
    ud = pd.read_csv(csv_path)
    return {nm: set(g.date) for nm, g in ud.groupby("name")}


def covered_map(bm_path):
    bm = pd.read_parquet(bm_path)
    bm["minute"] = pd.to_datetime(bm.minute, utc=True)
    return {coin: set(g.minute) for coin, g in bm.groupby("coin")}


def frame_with_F(cfg, name, usable, Fser):
    from peer_lib import build_frame
    a = build_frame(cfg["feat_dir"], name, cfg, usable)
    bins = pd.DatetimeIndex(a.bin)
    a["peer_f1"] = Fser.reindex(bins).values
    return a


def name_masks(a, cfg, common_str, covered, fvalid):
    return masks_for(a, cfg, common_str, covered, fvalid=fvalid)


def tune_name(panel, cfg, name, fit_pre, common_str, usable_all,
              covered_all, val_start):
    """Fit all grid combos on tune rows, predict val rows."""
    usable = usable_all.get(name, set())
    covered = covered_all.get(f"xyz:{name}", set())
    a = frame_with_F(cfg, name, usable, fit_pre[name]["F"])
    fvalid = a["peer_f1"].notna().values
    tr_mask, te_mask, trF, teF = name_masks(
        a, cfg, common_str, covered, fvalid)
    y = a[TARGET].values.astype(float)
    tune_edge = val_start - pd.Timedelta(minutes=PURGE_MIN)
    tune_idx = np.where(trF & (a.bin <= tune_edge).values)[0]
    val_idx = np.where(trF & (a.bin >= val_start).values)[0]
    if len(tune_idx) < 100 or len(val_idx) < 50:
        return [], []
    mats = transform(a, ALL_COLS)
    Xb = mats[BASE_COLS].values.astype(float)
    Xu = mats[U_COLS_FULL].values.astype(float)
    ytr, yv = y[tune_idx], y[val_idx]
    rows = []
    # ridge reference on tune rows
    for tag, Xall in (("R", Xb), ("RU", Xu)):
        pv = ridge_fit_pred(Xall[tune_idx], ytr, Xall[val_idx])
        rows.append(pd.DataFrame(dict(
            name=name, model=tag, variant="val", combo="ridge",
            bin=a.bin.values[val_idx], date=a.date.values[val_idx],
            y=yv, pred=pv)))
    for leaf, msl in GRID:
        for tag, Xall, cols in (("T", Xb, BASE_COLS),
                                ("TU", Xu, U_COLS_FULL)):
            if time.time() > DEADLINE:
                return rows, "deadline"
            m = tree_model(leaf, msl)
            m.fit(Xall[tune_idx], ytr)
            pv = m.predict(Xall[val_idx])
            rows.append(pd.DataFrame(dict(
                name=name, model=tag, variant="val",
                combo=f"l{leaf}_s{msl}",
                bin=a.bin.values[val_idx], date=a.date.values[val_idx],
                y=yv, pred=pv)))
    return rows, "ok"


def final_name(panel, cfg, name, fit_full, sel, common_str,
               usable_all, covered_all):
    usable = usable_all.get(name, set())
    covered = covered_all.get(f"xyz:{name}", set())
    a = frame_with_F(cfg, name, usable, fit_full[name]["F"])
    fvalid = a["peer_f1"].notna().values
    tr_mask, te_mask, trF, teF = name_masks(
        a, cfg, common_str, covered, fvalid)
    y = a[TARGET].values.astype(float)
    tr_idx, te_idx = np.where(trF)[0], np.where(teF)[0]
    if len(tr_idx) < 100 or len(te_idx) < 50:
        return [], "skip"
    mats = transform(a, ALL_COLS)
    Xb = mats[BASE_COLS].values.astype(float)
    Xu = mats[U_COLS_FULL].values.astype(float)
    ytr, yte = y[tr_idx], y[te_idx]
    rows = []
    specs = [("R", Xb, None), ("RU", Xu, None),
             ("T", Xb, sel["T"]), ("TU", Xu, sel["TU"])]
    for tag, Xall, combo in specs:
        if combo is None:
            pred = ridge_fit_pred(Xall[tr_idx], ytr, Xall[te_idx])
        else:
            if time.time() > DEADLINE:
                return rows, "deadline"
            leaf, msl = combo
            m = tree_model(leaf, msl)
            m.fit(Xall[tr_idx], ytr)
            pred = m.predict(Xall[te_idx])
        rows.append(pd.DataFrame(dict(
            name=name, model=tag, sample="matched",
            combo=(f"l{combo[0]}_s{combo[1]}" if combo else "ridge"),
            bin=a.bin.values[te_idx], date=a.date.values[te_idx],
            y=yte, pred=pred)))
    return rows, "ok"


def equal_name_val_mse(val_preds):
    """val_preds: name,model,combo,date,y,pred -> equal-name val MSE."""
    out = {}
    for (model, combo), g in val_preds.groupby(["model", "combo"]):
        mse = g.assign(se=(g.y - g.pred) ** 2) \
               .groupby("name").se.mean()
        out[(model, combo)] = float(mse.mean())
    return out


def run_panel(panel, cfg):
    print(f"=== {panel} ===", flush=True)
    pkl = PEER / f"peer_fit_{panel}.pkl"
    with open(pkl, "rb") as fh:
        rec = pickle.load(fh)
    fits_full, G_bins, common_dates = rec["fits"], rec["G_bins"], \
        rec["common_dates"]
    common_str = [d.strftime("%Y-%m-%d") for d in common_dates]
    val_start = VAL_START[panel]
    usable_all = usable_map(cfg["usable_csv"])
    covered_all = covered_map(cfg["bm_parquet"])
    names = cfg["names"]

    # --- pre-validation peer PCA (tuning phase only) ---
    edge = val_start - pd.Timedelta(minutes=PURGE_MIN)
    G_pre = pd.DatetimeIndex([b for b in G_bins if b <= edge])
    wide = rv_panel(cfg["feat_dir"], names)
    fits_pre = fit_peer_factors(wide, names, G_pre)
    for n in names:
        fits_pre[n]["F"] = factor_series(wide, fits_pre[n])[0]
    print(f"G_pre={len(G_pre)} val_start={val_start.date()}",
          flush=True)

    # --- pass 1: tuning ---
    val_frames = []
    done_names = []
    for n in names:
        if time.time() > DEADLINE:
            print("deadline before tune", n, flush=True)
            break
        rows, status = tune_name(panel, cfg, n, fits_pre,
                                 common_str, usable_all, covered_all,
                                 val_start)
        if rows:
            val_frames += rows
        done_names.append(n)
        print(f"  tune {n}: {status} rows={len(rows)} "
              f"t={time.time()-T0:.0f}s", flush=True)
    val_preds = pd.concat(val_frames, ignore_index=True) \
        if val_frames else pd.DataFrame()
    if len(val_preds):
        val_preds.to_parquet(OUT / f"val_preds_{panel}.parquet",
                             index=False)

    # --- selection: equal-name val MSE per variant ---
    sel = {"T": None, "TU": None}
    crit_rows = []
    if len(val_preds):
        crit = equal_name_val_mse(val_preds)
        # ridge val reference per variant (same val rows)
        for variant, model_tag in (("T", "T"), ("TU", "TU")):
            combos = [(l, s) for l, s in GRID]
            scores = {c: crit.get((model_tag, f"l{c[0]}_s{c[1]}"))
                      for c in combos}
            scores = {k: v for k, v in scores.items() if v is not None}
            best = min(scores, key=scores.get) if scores else None
            sel[variant] = best
            # common-best sensitivity: argmin of summed variants? ->
            # record per-combo equal-name val MSE for both variants
            for c in combos:
                key = f"l{c[0]}_s{c[1]}"
                crit_rows.append(dict(
                    panel=panel, variant=variant, combo=key,
                    val_mse=crit.get((model_tag, key)),
                    selected=(c == best)))
        # ridge val refs
        for tag in ("R", "RU"):
            crit_rows.append(dict(panel=panel, variant=tag,
                                  combo="ridge",
                                  val_mse=crit.get((tag, "ridge")),
                                  selected=False))
        pd.DataFrame(crit_rows).to_csv(
            OUT / f"val_crit_{panel}.csv", index=False)
        print(f"selection: T={sel['T']} TU={sel['TU']}", flush=True)
    if sel["T"] is None or sel["TU"] is None:
        print(f"{panel}: incomplete tuning -> skip final", flush=True)
        return

    # --- pass 2: final fits on full pretest matched rows ---
    test_frames = []
    for n in names:
        if time.time() > DEADLINE:
            print("deadline before final", n, flush=True)
            break
        rows, status = final_name(panel, cfg, n, fits_full, sel,
                                  common_str, usable_all, covered_all)
        if rows:
            test_frames += rows
        print(f"  final {n}: {status} t={time.time()-T0:.0f}s",
              flush=True)
        if test_frames:
            pd.concat(test_frames, ignore_index=True).to_parquet(
                OUT / f"preds_tree_{panel}.parquet", index=False)
    if test_frames:
        pd.concat(test_frames, ignore_index=True).to_parquet(
            OUT / f"preds_tree_{panel}.parquet", index=False)
        print(f"{panel}: wrote {sum(len(r) for r in test_frames)} "
              f"rows", flush=True)


def main():
    panels = sys.argv[1:] or ["june15", "oct17", "oct9"]
    for p in panels:
        if p not in PANELS:
            continue
        run_panel(p, PANELS[p])
        if time.time() > DEADLINE:
            print("GLOBAL DEADLINE", flush=True)
            break
    print(f"total {time.time()-T0:.0f}s", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
