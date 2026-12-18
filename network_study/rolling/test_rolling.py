"""Deterministic fixtures exercise chronology only. No fixture enters result tables."""
import sys
from pathlib import Path
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest
from threadpoolctl import threadpool_limits

sys.path.insert(0, str(Path(__file__).parent))
from panel import labels
from engine import forecast, Plan, split, peer_projection
from metrics import summarize, block_counts
from workshop_benchmark.bench import XP_COLS, ridge_fit
from analysis_common import U_COLS, Z_COLS, transform
import features as F


@pytest.fixture
def case():
    idx = pd.date_range('2026-05-01', periods=288*6, freq='5min', tz='UTC')
    rng = np.random.default_rng(99)
    cols = XP_COLS+U_COLS+Z_COLS
    df = pd.DataFrame(rng.random((len(idx), len(cols))), index=idx, columns=cols)
    df['available'] = True
    df['mature'] = idx+pd.Timedelta('21min')
    df['y'] = df.x_rv*.1+rng.random(len(df))
    wide = pd.DataFrame(rng.random((len(idx), 3)), index=idx, columns=['A', 'B', 'C'])
    plan = Plan(idx[0], idx[864], idx[-1]+F.BIN, pd.Timedelta('2D'), pd.Timedelta('1D'),
                ('static', 'rolling', 'expanding'), ('ridge',), (1., 10.), True, True)
    with threadpool_limits(limits=1):
        yield df, wide, plan


@pytest.mark.parametrize('target,h', [('rv', 15), ('ret', 5), ('rv', 30), ('ret', 10)])
def test_label_clock_and_missing_minutes(target, h):
    idx = pd.date_range('2026-05-01', periods=60, freq='min', tz='UTC')
    mid = pd.Series(np.arange(60)+10., index=idx)
    grid = idx[::5]
    lab = labels(mid, grid[:-1], target, h)
    expected = np.diff(np.log(mid.iloc[5:6+h]))
    assert lab.y.iloc[0] == pytest.approx(np.linalg.norm(expected) if target == 'rv' else expected.sum())
    assert lab.mature.iloc[0] == idx[6+h]
    if (target, h) in [('rv', 15), ('ret', 5)]:
        original = F.targets(mid, grid)[f'fwd_{target}_{h}m']
        ok = lab.y.notna().values
        np.testing.assert_allclose(lab.y.values[ok], original.values[ok], atol=1e-12)
    assert pd.isna(lab.y.iloc[-1])
    mid.iloc[8] = np.nan
    assert pd.isna(labels(mid, grid[:-1], target, h).y.iloc[0])


def test_refits_real_time_purge_and_coverage(case):
    df, wide, plan = case
    df.iloc[800:862, df.columns.get_loc('available')] = False
    df.iloc[943, df.columns.get_loc('y')] = np.nan
    p, log = forecast(df, wide, 'A', plan)
    assert len(p) == 863 and p.bin.is_unique
    assert (log.last_mature <= log.cutoff).all()
    assert (log.last_inner <= log.val_start).all()
    assert log.groupby('mode').cutoff.nunique().to_dict() == dict(static=1, rolling=3, expanding=3)
    rolling = log[log['mode'] == 'rolling']
    assert (rolling.first_train >= rolling.cutoff-plan.window).all()
    tr, te = split(df, df.available, plan.earliest, plan.start, plan.stop)
    assert tr[-1] == 799 and te[0] == 864
    assert 943 in te
    for left, cut, right in plan.intervals('expanding'):
        assert left == plan.earliest and right <= plan.stop


def test_future_changes_cannot_change_first_refit_or_tuning(case):
    df, wide, plan = case
    plan = replace(plan, modes=('rolling',))
    p, log = forecast(df, wide, 'A', plan)
    df.loc[df.mature > plan.start, 'y'] += 1000
    df.loc[df.index > plan.start, XP_COLS+U_COLS+Z_COLS] *= 100
    wide.loc[wide.index > plan.start] *= 23
    other, log2 = forecast(df, wide, 'A', plan)
    pd.testing.assert_series_equal(p.drop(columns='y').iloc[0], other.drop(columns='y').iloc[0])
    pd.testing.assert_frame_equal(log[log.cutoff == plan.start], log2[log2.cutoff == plan.start])


def test_static_scaling_and_legacy_prediction_parity(case):
    df, wide, plan = case
    plan = replace(plan, modes=('static',), alphas=(10.,), peer=False)
    tr, te = split(df, df.available, plan.earliest, plan.start, plan.stop)
    x = transform(df, XP_COLS).to_numpy()
    expected = ridge_fit(x[tr], df.y.values[tr], x[te], 10.)
    p, _ = forecast(df, wide, 'A', plan)
    np.testing.assert_allclose(p.static_ridge_XP, expected)
    assert tr[-1] == te[0]-5


def test_peer_fit_excludes_test_and_own_asset(case):
    df, wide, plan = case
    a = wide[['B', 'C']].to_numpy()
    tr, te = np.arange(500), np.arange(500, 600)
    train, test = peer_projection(a, tr, te)
    a[te] += 2
    np.testing.assert_allclose(train, peer_projection(a, tr, te)[0])
    p, _ = forecast(df, wide, 'A', plan)
    wide['A'] = np.nan
    q, _ = forecast(df, wide, 'A', plan)
    pd.testing.assert_frame_equal(p, q)


def test_boosted_chronological_validation(case):
    df, wide, plan = case
    plan = replace(plan, modes=('rolling',), models=('hgb',), network=False,
                   stop=plan.start+F.BIN)
    p, log = forecast(df, wide, 'A', plan)
    assert len(p) == 1 and len(log) == 4
    assert (log.last_inner <= log.val_start).all()
    assert log.chosen.str.startswith('(').all()


def test_workshop_hgb_matches_original(case):
    from workshop_benchmark.bench import hgb_fit
    df, wide, plan = case
    plan = replace(plan, modes=('static',), models=('hgb',), network=False,
                   peer=False, tree_specs=('XP',), workshop_hgb=True)
    p, log = forecast(df, wide, 'A', plan)
    tr, te = split(df, df.available, plan.earliest, plan.start, plan.stop)
    x = transform(df, XP_COLS).to_numpy()
    np.testing.assert_allclose(p.static_hgb_XP, hgb_fit(x[tr], df.y.values[tr], x[te]))
    assert log.chosen.tolist() == ['workshop']


def test_trade_prefix_invariance():
    grid = pd.date_range('2026-10-01', periods=6, freq='5min', tz='UTC')
    rows = []
    for i, (b, s) in enumerate(zip('abacde', 'decfab')):
        for side, who in [('buy', b), ('sell', s)]:
            rows.append(dict(trade_id=i, timestamp=grid[0]+pd.Timedelta(minutes=i*4),
                             address=who, side=side, notional=100+i*3,
                             crossed=side == 'buy', price=1.+i))
    fills = pd.DataFrame(rows)
    def build(f, g):
        tr = F.build_trades(f, 'xyz:TEST')
        return (F.agg_xu(f, tr, g), F.network_features(tr, g, chronological_codes=True))
    for old, new in zip(build(fills[fills.timestamp < grid[3]], grid[:4]), build(fills, grid)):
        pd.testing.assert_frame_equal(old, new.iloc[:3])


def test_graph_parity():
    from graph import statistics
    rng = np.random.default_rng(7)
    grid = pd.date_range('2026-05-01', periods=25, freq='5min', tz='UTC')
    tr = pd.DataFrame(dict(timestamp=grid[:-1].repeat(15),
                           buy_addr=rng.integers(0, 30, 360),
                           sell_addr=rng.integers(0, 30, 360),
                           notional=rng.random(360)))
    original = F.network_features(tr, grid, chronological_codes=True)
    fast = F.network_features(tr, grid, chronological_codes=True, graph_stats=statistics)
    np.testing.assert_allclose(original, fast, atol=1e-10)


def test_calendar_blocks_and_matched_errors(case):
    df, wide, plan = case
    p, _ = forecast(df, wide, 'A', plan)
    p['rolling_ridge_XPU'] = p.rolling_ridge_XP
    scores, comparisons, _, overlap = summarize(p, block=1)
    assert len(overlap) == 6
    matched = comparisons[(comparisons.a == 'rolling_ridge_XPU') &
                          (comparisons.b == 'rolling_ridge_XP')]
    assert (matched[['pct', 'lo', 'hi']] == 0).all().all()
    assert (block_counts(11, 3, 40, 7).sum(axis=1) == 11).all()
    with pytest.raises(ValueError):
        summarize(pd.concat([p, p]))
