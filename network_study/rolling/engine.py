"""Chronological calibrations on a regular UTC grid. All cutoffs are bin starts."""
from dataclasses import dataclass
from itertools import product

import numpy as np
import pandas as pd

from analysis_common import transform, U_COLS, Z_COLS
from workshop_benchmark.bench import XP_COLS, ridge_fit, hgb_fit
from boosted_wallet_benchmark.tree_lib import GRID, tree_model


@dataclass(frozen=True)
class Plan:
    earliest: pd.Timestamp
    start: pd.Timestamp
    stop: pd.Timestamp
    window: pd.Timedelta = pd.Timedelta(days=28)
    every: pd.Timedelta = pd.Timedelta(days=7)
    modes: tuple = ('static', 'rolling')
    models: tuple = ('ridge',)
    alphas: tuple = (1., 10., 100.)
    network: bool = False
    peer: bool = False
    tree_specs: tuple = ()
    freeze_tree_grid: bool = False
    workshop_hgb: bool = False

    def __post_init__(self):
        if not (self.earliest < self.start < self.stop):
            raise ValueError('Require training history before a non-empty test interval')
        for delta in (self.window, self.every):
            if delta <= pd.Timedelta(0) or delta % pd.Timedelta(minutes=5):
                raise ValueError('Use positive multiples of five minutes')
        if not self.alphas or not all(np.isfinite(a) and a > 0 for a in self.alphas):
            raise ValueError('Invalid alpha grid')

    def intervals(self, mode):
        if mode not in ('expanding', 'rolling', 'static'):
            raise ValueError(mode)
        cut = self.start
        while cut < self.stop:
            left = max(self.earliest, cut-self.window) if mode == 'rolling' else self.earliest
            right = self.stop if mode == 'static' else min(cut+self.every, self.stop)
            yield left, cut, right
            cut = right


def peer_projection(peers, train, test):
    """Leave-one-out PC1 of trailing RV, same correlation PCA as peer_lib."""
    center = peers[train].mean(axis=0)
    scale = peers[train].std(axis=0)
    if np.any(scale <= 0):
        raise ValueError('Constant peer in training data')
    x = (peers[train]-center)/scale
    _, v = np.linalg.eigh(x.T @ x)
    w = v[:, -1]
    if w.sum() < 0:
        w = -w
    return x @ w, ((peers[test]-center)/scale) @ w


def split(df, available, left, cut, right):
    train = np.flatnonzero(available & (df.index >= left) &
                           (df.mature <= cut) & np.isfinite(df.y))
    # Predict without inspecting whether the future target will be observable.
    test = np.flatnonzero(available & (df.index >= cut) & (df.index < right))
    return train, test


def predict(model, param, x, y, test):
    if model == 'ridge':
        return ridge_fit(x, y, test, alpha=param)
    if model == 'hgb':
        if param == 'workshop':
            return hgb_fit(x, y, test)
        return tree_model(*param).fit(x, y).predict(test)
    raise ValueError(model)


def fit_pair(x, train, test, factor):
    a, b = x[train], x[test]
    if factor is not None:
        a, b = np.column_stack([a, factor[0]]), np.column_stack([b, factor[1]])
    return a, b


def forecast(df, wide, tag, plan):
    if not df.index.is_monotonic_increasing or df.index.has_duplicates:
        raise ValueError('Expected ordered unique UTC bins')
    if not df.index.equals(wide.index):
        raise ValueError('Misaligned peer matrix')
    cols = {'XP': XP_COLS, 'XPU': XP_COLS+U_COLS}
    if plan.network:
        cols['XPZ'] = XP_COLS+U_COLS+Z_COLS
    features = transform(df, list(cols.values())[-1])
    matrices = {s: features[c].to_numpy(float) for s, c in cols.items()}
    y = df.y.to_numpy()
    available = df.available.to_numpy().copy()
    if plan.peer:
        peers = wide.drop(columns=tag).to_numpy(float)
        if peers.shape[1] < 1:
            raise ValueError('Need another contract to fit peer PC1')
        available &= np.isfinite(peers).all(axis=1)
    outputs, logs = [], []
    for mode in plan.modes:
        chunks = []
        frozen = {}
        for left, cut, right in plan.intervals(mode):
            tr, te = split(df, available, left, cut, right)
            if not len(te):
                continue
            if len(tr) < 100:
                raise ValueError(f'{tag}: only {len(tr)} mature rows before {cut}')
            # Validate on the last fifth of available history, with a second purge.
            boundary = df.index[tr[int(.8*len(tr))]]
            inner = tr[(df.mature.iloc[tr] <= boundary).to_numpy()]
            val = tr[df.index[tr] >= boundary]
            if len(inner) < 50 or len(val) < 10:
                raise ValueError('Insufficient purged validation history')
            if plan.peer:
                final_f = peer_projection(peers, tr, te)
                inner_f = peer_projection(peers, inner, val)
            pred = pd.DataFrame({'y': y[te]}, index=df.index[te])
            for model, (spec, x), controlled in product(
                    plan.models, matrices.items(), [False, True] if plan.peer else [False]):
                variant = spec + ('F' if controlled else '')
                if model == 'hgb' and plan.tree_specs and variant not in plan.tree_specs:
                    continue
                label = model + '_' + variant
                grid = plan.alphas if model == 'ridge' else GRID
                if model == 'hgb' and plan.workshop_hgb:
                    grid = ['workshop']
                if label in frozen:
                    grid = [frozen[label]]
                scores = []
                if len(grid) > 1:
                    a, b = fit_pair(x, inner, val, inner_f if controlled else None)
                    for param in grid:
                        p = predict(model, param, a, y[inner], b)
                        scores.append(float(np.mean((p-y[val])**2)))
                best = grid[np.argmin(scores)] if scores else grid[0]
                if model == 'hgb' and plan.freeze_tree_grid:
                    frozen[label] = best
                a, b = fit_pair(x, tr, te, final_f if controlled else None)
                pred[label] = predict(model, best, a, y[tr], b)
                logs.append(dict(tag=tag, mode=mode, spec=label, left=left, cutoff=cut,
                                 right=right, first_train=df.index[tr[0]],
                                 last_mature=df.mature.iloc[tr[-1]], n_train=len(tr),
                                 val_start=boundary, last_inner=df.mature.iloc[inner[-1]],
                                 n_val=len(val), chosen=str(best), val_mses=str(scores),
                                 n_forecasts=len(te), n_scored=int(np.isfinite(y[te]).sum())))
            chunks.append(pred)
        if not chunks:
            raise ValueError(f'No forecasts for {tag}')
        p = pd.concat(chunks).add_prefix(mode+'_').rename(columns={mode+'_y': 'y'})
        if outputs and not outputs[0].index.equals(p.index):
            raise ValueError('Evaluation dates differ')
        outputs.append(p if not outputs else p.drop(columns='y'))
    result = pd.concat(outputs, axis=1).rename_axis('bin')
    if not np.isfinite(result.drop(columns='y')).all().all():
        raise ValueError('Missing forecast')
    result = result[np.isfinite(result.y)].copy()
    if result.empty:
        raise ValueError('No observed labels')
    result['tag'] = tag
    return result.reset_index(), pd.DataFrame(logs)
