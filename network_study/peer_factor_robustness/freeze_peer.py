"""Freeze peer-factor fits + coverage BEFORE scoring (protocol_peer.md).

Per panel: usable days -> common test dates -> per-name native train
bin sets -> common train rows G (all names train-valid AND all rv15
finite) -> per-name peer PC1/EW fits on G only. Writes
peer_fit_{panel}.pkl + coverage_peer_{panel}.csv +
common_dates_{panel}.csv. No labels are scored here (y used only for
isfinite mask, identical to prior coverage freezes).
"""
import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from peer_lib import (PANELS, PURGE, TARGET, factor_series,  # noqa: E402
                      fit_peer_factors, rv_panel)

DATA_ROOT = HERE.parent.parent / "data" / "clean" / "hyperliquid"


def usable_map(csv_path):
    ud = pd.read_csv(csv_path)
    return {nm: set(g.date) for nm, g in ud.groupby("name")}


def covered_map(bm_path):
    bm = pd.read_parquet(bm_path)
    bm["minute"] = pd.to_datetime(bm.minute, utc=True)
    return {coin: set(g.minute) for coin, g in bm.groupby("coin")}


def cov_ok_bins(ends, covered_min):
    mins = covered_min
    last_cov = max(mins) if mins else None
    ok = np.ones(len(ends), dtype=bool)
    for i, e_ts in enumerate(ends):
        if last_cov is not None and e_ts + pd.Timedelta(minutes=15) \
                > last_cov:
            ok[i] = False
            continue
        need = [e_ts + pd.Timedelta(minutes=k) for k in range(0, 16)]
        if not all(t in mins for t in need):
            ok[i] = False
    return ok


def native_train_bins(cfg, name, usable_dates, covered_min):
    """Bins that are native train rows (no F requirement)."""
    fp = cfg["feat_dir"] / f"features_{name.upper()}.parquet"
    df = pd.read_parquet(fp, columns=["bin", "date", TARGET]) \
        .sort_values("bin").reset_index(drop=True)
    m = (df.bin >= cfg["analysis_start"]) & \
        (df.bin <= cfg["analysis_end"])
    df = df.loc[m]
    df = df.loc[df.date.isin(usable_dates)]
    y = df[TARGET].values.astype(float)
    ends = df.bin + pd.Timedelta(minutes=5)
    cov_ok = cov_ok_bins(ends, covered_min)
    mask = ((df.bin >= cfg["train_row_start"]).values &
            (df.bin < cfg["test_start"] - PURGE).values &
            np.isfinite(y) & cov_ok)
    return set(pd.DatetimeIndex(df.bin)[mask])


def main():
    for panel, cfg in PANELS.items():
        print(f"=== {panel} ===", flush=True)
        usable = usable_map(cfg["usable_csv"])
        covered = covered_map(cfg["bm_parquet"])
        names = cfg["names"]

        # common test dates (coverage-only): usable in every name
        t0, t1 = cfg["test_start"].date(), cfg["test_end"].date()
        sets = []
        for n in names:
            ds = {pd.Timestamp(d).date() for d in usable.get(n, set())}
            sets.append({d for d in ds if t0 <= d <= t1})
        common = sorted(set.intersection(*sets)) if sets else []
        common_ts = [pd.Timestamp(d, tz="UTC") for d in common]
        pd.DataFrame({"date": common}).to_csv(
            HERE / f"common_dates_{panel}.csv", index=False)
        print(f"common test dates: {len(common)}", flush=True)

        # native train bin sets per name
        tr_sets = {}
        for n in names:
            coin = f"xyz:{n}"
            tr_sets[n] = native_train_bins(
                cfg, n, usable.get(n, set()), covered.get(coin, set()))
            print(f"  {n}: native train bins={len(tr_sets[n])}",
                  flush=True)

        # G = bins train-valid for ALL names
        G_bins = set.intersection(*tr_sets.values())
        print(f"G (all-name train intersection): {len(G_bins)}",
              flush=True)

        # peer rv15 panel; keep only bins where every name's rv15 finite
        wide = rv_panel(cfg["feat_dir"], names)
        allfin = wide.notna().all(axis=1)
        G_bins = sorted(b for b in G_bins
                        if b in wide.index and allfin.loc[b])
        G_idx = pd.DatetimeIndex(G_bins)
        print(f"G after rv15 completeness: {len(G_idx)}", flush=True)

        fits = fit_peer_factors(wide, names, G_idx)
        # freeze F/FEW series per name (full grid, frozen stats)
        for n in names:
            F, FEW = factor_series(wide, fits[n])
            fits[n]["F"] = F
            fits[n]["FEW"] = FEW

        with open(HERE / f"peer_fit_{panel}.pkl", "wb") as fh:
            pickle.dump(dict(fits=fits, G_bins=G_idx,
                             common_dates=common_ts,
                             n_common=len(common)), fh)

        # coverage diagnostics
        rows = []
        for n in names:
            peers = fits[n]["peers"]
            rows.append(dict(
                panel=panel, name=n, n_peers=len(peers),
                n_native_train=len(tr_sets[n]),
                n_G=len(G_idx),
                pc1_eig_share=fits[n]["eig_share"],
                pc1_eig_top=fits[n]["eig_top"],
                loading_stab=fits[n]["stab"],
                n_common_dates=len(common)))
        pd.DataFrame(rows).to_csv(
            HERE / f"coverage_peer_{panel}.csv", index=False)
        # eigen/loadings detail
        eig_rows = []
        for n in names:
            f = fits[n]
            top = sorted(zip(f["peers"], f["w"]),
                         key=lambda t: -abs(t[1]))[:5]
            eig_rows.append(dict(
                panel=panel, name=n,
                eig_share=f["eig_share"], stab=f["stab"],
                top_peer=top[0][0], top_loading=round(top[0][1], 4),
                loadings=";".join(f"{p}:{v:.3f}" for p, v in top)))
        pd.DataFrame(eig_rows).to_csv(
            HERE / f"eigen_peer_{panel}.csv", index=False)
        print(f"wrote peer_fit_{panel}.pkl", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
