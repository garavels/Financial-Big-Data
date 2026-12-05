"""Shared helpers for boosted-wallet benchmark (protocol_tree.md)."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
PEER = HERE.parent / "peer_factor_robustness"
sys.path.insert(0, str(PEER))
sys.path.insert(0, str(HERE.parent))
from peer_lib import (PANELS, PURGE, TARGET, U_COLS, XP_COLS,  # noqa: E402
                      build_frame, masks_for, transform)

VAL_START = {
    "june15": pd.Timestamp("2026-05-25", tz="UTC"),
    "oct17": pd.Timestamp("2026-09-25", tz="UTC"),
    "oct9": pd.Timestamp("2026-09-25", tz="UTC"),
}
GRID = [(l, s) for l in (7, 15) for s in (50, 150)]
BASE_COLS = XP_COLS + ["peer_f1"]
U_COLS_FULL = BASE_COLS + U_COLS
ALL_COLS = sorted(set(BASE_COLS + U_COLS_FULL))


def tree_model(leaf, msl, seed=0):
    from sklearn.ensemble import HistGradientBoostingRegressor
    return HistGradientBoostingRegressor(
        max_leaf_nodes=leaf, min_samples_leaf=msl,
        learning_rate=0.05, max_iter=100, early_stopping=False,
        l2_regularization=0.0, random_state=seed)


def ridge_fit_pred(Xtr, ytr, Xte, alpha=10.0):
    from sklearn.linear_model import Ridge
    from sklearn.preprocessing import StandardScaler
    sc = StandardScaler().fit(Xtr)
    m = Ridge(alpha=alpha).fit(sc.transform(Xtr), ytr)
    return m.predict(sc.transform(Xte))
