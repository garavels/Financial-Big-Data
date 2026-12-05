"""Shared feature-set definitions and preprocessing for cluster/predict."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from config import ANALYSIS_END, ANALYSIS_START, DATA

X_COLS = ["x_ret", "x_ret_lag1", "x_rv", "x_rv_lag1", "x_vol",
          "x_ntrades", "x_ofi", "x_spread", "x_bookimb", "us_open"]
U_COLS = ["u_nwallets", "u_volhhi", "u_top1", "u_top5", "u_walletcv",
          "u_poschurn", "u_takerhhi", "u_makerhhi", "u_ntakers",
          "u_tradeszmean", "u_tradeszcv"]
Z_COLS = ["z_nnodes", "z_density", "z_evec_mean", "z_evec_std",
          "z_evec_top1", "z_cwof", "z_assort", "z_clust", "z_ncomp",
          "z_lccshare", "z_edgejacc"]

SETS = {"A": X_COLS, "B": X_COLS + U_COLS, "C": X_COLS + U_COLS + Z_COLS}

# positive-skewed count/volume features -> log1p before standardization
LOG1P = {"x_vol", "x_ntrades", "u_nwallets", "u_ntakers",
         "u_tradeszmean", "z_nnodes", "z_ncomp"}

TARGETS = ["fwd_ret_5m", "fwd_rv_15m"]


def load_features(tag: str, placebo: bool = False) -> pd.DataFrame:
    suffix = "_placebo" if placebo else ""
    return pd.read_parquet(
        DATA / "features" / f"features_{tag}{suffix}.parquet")


def analysis_frame(df: pd.DataFrame) -> pd.DataFrame:
    """Restrict to analysis window, sorted by bin."""
    m = (df.date >= ANALYSIS_START) & (df.date <= ANALYSIS_END)
    return df.loc[m].sort_values("bin").reset_index(drop=True)


def transform(df: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    """log1p for skewed features; NaN -> 0 (documented imputation)."""
    out = pd.DataFrame(index=df.index)
    for c in cols:
        v = df[c].astype(float)
        if c in LOG1P:
            v = np.log1p(np.clip(v, 0, None))
        out[c] = v.fillna(0.0)
    return out


def split_idx(n: int, frac: float = 0.7):
    """Chronological train/test split indices."""
    cut = int(n * frac)
    return np.arange(cut), np.arange(cut, n)
