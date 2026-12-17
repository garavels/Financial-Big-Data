"""Recheck the saved runs and summarize cache sizes without rereading all fills."""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

from download import ROOT, ORIG17, NEW9, JUNE15, REV
from metrics import summarize
from panel import read_panel
from workshop_benchmark.bench import XP_COLS, U_COLS, transform, ridge_fit


def check_workshop(frame, folder, meta):
    """Replay the fixed-alpha controls with their own non-peer eligibility mask."""
    log = pd.read_csv(folder/'calibrations.csv')
    data, _ = read_panel('oct17', meta['tags'], pd.Timestamp(meta['first']),
                         pd.Timestamp(meta['stop']), 'rv', 15)
    for tag, df in data.items():
        g = frame.loc[tag]
        for spec, cols in [('ridge_XP', XP_COLS), ('ridge_XPU', XP_COLS+U_COLS)]:
            x = transform(df, cols).to_numpy()
            for r in log[(log.tag == tag) & (log.spec == spec)].itertuples():
                train = ((df.index >= pd.Timestamp(r.left)) & df.available &
                         df.mature.le(pd.Timestamp(r.cutoff)) & df.y.notna())
                mask = (g.index >= pd.Timestamp(r.cutoff)) & (g.index < pd.Timestamp(r.right))
                if train.sum() != r.n_train or mask.sum() != r.n_scored:
                    raise ValueError(f'Incorrect workshop window for {tag} at {r.cutoff}')
                idx = df.index.get_indexer(g.index[mask])
                if (idx < 0).any():
                    raise ValueError('Unexpected forecast timestamp')
                expected = ridge_fit(x[train], df.y.to_numpy()[train], x[idx], 10.)
                np.testing.assert_allclose(g.loc[mask, r.mode+'_'+spec], expected,
                                           rtol=1.e-10, atol=1.e-14)


def cache_audit():
    sizes = {}
    for stream in ['books', 'fills', 'trades', 'xu', 'network']:
        paths = list((ROOT/stream).rglob('*.parquet'))
        sizes[stream] = dict(files=len(paths), bytes=sum(f.stat().st_size for f in paths))
    rows = []
    for file in sorted((ROOT/'xu').glob('*.parquet')):
        day = file.stem
        f = pd.read_parquet(file, columns=['tag', 'x_ntrades'])
        totals = f.groupby('tag').x_ntrades.sum()
        fills = pq.read_metadata(ROOT/'fills'/file.name).num_rows
        if totals.sum()*2 != fills:
            raise ValueError(f'Unpaired fill count on {day}')
        for panel, tags in ([('june15', JUNE15)] if day < '2026-07-01'
                            else [('oct17', ORIG17), ('oct9', NEW9)]):
            matched = totals[totals.index.isin(tags)]
            rows.append(dict(panel=panel, date=day, names=len(matched),
                             trades=int(matched.sum())))
    return sizes, pd.DataFrame(rows)


def check(folder, panel):
    ref, fixed = None, None
    results = []
    keys = ['core', 'tree', 'rv', 'ret', 'expanding']
    if panel == 'oct17':
        keys.append('workshop')
    for key in keys:
        path = folder/panel/key
        meta = json.loads((path/'config.json').read_text())
        p = pd.read_parquet(path/'predictions.parquet').set_index(['tag', 'bin']).sort_index()
        if (meta['reservoir_revision'] != REV or not p.index.is_unique or len(p) != meta['rows']
                or not np.isfinite(p.to_numpy()).all()):
            raise ValueError(path)
        if key == 'core':
            ref, fixed = p.y, p
        elif key != 'ret':
            pd.testing.assert_series_equal(p.y, ref, check_exact=True)
            if key == 'tree':
                pd.testing.assert_frame_equal(p[fixed.columns], fixed, check_exact=True)
            if key == 'expanding':
                static = fixed.filter(regex='^static_')
                pd.testing.assert_frame_equal(p[static.columns], static, check_exact=True)
            if key == 'workshop':
                if not meta['workshop_hgb']:
                    raise ValueError('Expected original tree parameters')
                # The peer runs require three observed trailing bins. Without
                # that control the workshop can retain additional training rows.
                check_workshop(p, path, meta)
        log = pd.read_csv(path/'calibrations.csv')
        for c in ['left', 'first_train', 'last_mature', 'cutoff', 'last_inner', 'val_start']:
            log[c] = pd.to_datetime(log[c], utc=True)
        if not ((log.left <= log.first_train) & (log.last_mature <= log.cutoff)
                & (log.last_inner <= log.val_start)).all():
            raise ValueError(f'Unsafe date in {path}')
        mode = 'expanding' if key == 'expanding' else 'rolling'
        rolling = log[log['mode'] == mode]
        if mode == 'rolling' and not (rolling.first_train >= rolling.cutoff-pd.Timedelta(meta['window'])).all():
            raise ValueError(f'History too long in {path}')
        if mode == 'expanding' and rolling.groupby('tag').first_train.nunique().max() != 1:
            raise ValueError(f'Expanding history start changed in {path}')
        expected = pd.date_range(meta['start'], meta['stop'], inclusive='left',
                                 freq=pd.Timedelta(meta['every']))
        for _, group in rolling.groupby(['tag', 'spec']):
            if not pd.DatetimeIndex(group.cutoff).equals(expected):
                raise ValueError(f'Unexpected refit schedule in {path}')
        counts = log.groupby(['mode', 'tag', 'spec']).cutoff.nunique()
        if counts.loc['static'].max() != 1 or counts.loc[mode].min() < 2:
            raise ValueError(f'Missing refits in {path}')
        if not (log.groupby(['mode', 'spec']).n_scored.sum() == len(p)).all():
            raise ValueError(f'Unmatched rows in {path}')
        for row in pd.read_csv(path/'scores.csv').itertuples():
            series = p if row.tag == 'pooled' else p.loc[row.tag]
            loss = np.mean((series.y-series[row.spec])**2)
            np.testing.assert_allclose(loss, row.mse, rtol=1e-9, atol=1e-15)
        results.append(dict(panel=panel, run=key, rows=len(p),
                            mode=mode, refits=int(counts.loc[mode].min()),
                            first=str(p.index.get_level_values('bin').min()),
                            last=str(p.index.get_level_values('bin').max())))
    return results


def sensitivity(folder, panel):
    """Recompute primary uncertainty under shorter and longer blocks."""
    path = folder/panel/'rv'
    p = pd.read_parquet(path/'predictions.parquet')
    saved = pd.read_csv(path/'contrasts.csv')
    rows = []
    for block in [1, 3, 5]:
        _, table, per_name, _ = summarize(p, block=block)
        if block == 3:
            pd.testing.assert_frame_equal(saved, table, rtol=1e-9, atol=1e-10)
        for a, b in [('rolling_ridge_XPU', 'rolling_ridge_XP'),
                     ('rolling_ridge_XPUF', 'rolling_ridge_XPF'),
                     ('rolling_ridge_XPZ', 'rolling_ridge_XPU')]:
            row = table[(table.a == a) & (table.b == b) &
                        (table.aggregation == 'equal_name')].iloc[0]
            vals = per_name[(per_name.a == a) & (per_name.b == b)].set_index('tag').pct
            loo = (vals.sum()-vals)/(len(vals)-1)
            rows.append(dict(panel=panel, block=block, a=a, b=b, pct=row.pct,
                             lo=row.lo, hi=row.hi, loo_min=loo.min(), loo_max=loo.max(),
                             strongest=vals.idxmin(), weakest=vals.idxmax(),
                             without_weakest=loo[vals.idxmax()]))
    return rows


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('results', type=Path)
    ap.add_argument('output', type=Path)
    args = ap.parse_args()
    runs = [r for panel in ['june15', 'oct17', 'oct9'] for r in check(args.results, panel)]
    extra = [r for panel in ['june15', 'oct17', 'oct9'] for r in sensitivity(args.results, panel)]
    sizes, daily = cache_audit()
    args.output.mkdir(exist_ok=False, parents=True)
    (args.output/'cache.json').write_text(json.dumps(sizes, indent=2)+'\n')
    daily.to_csv(args.output/'coverage.csv', index=False)
    pd.DataFrame(extra).to_csv(args.output/'sensitivity.csv', index=False)
    pd.DataFrame(runs).to_csv(args.output/'checks.csv', index=False)
    print(pd.DataFrame(runs).to_string(index=False))
