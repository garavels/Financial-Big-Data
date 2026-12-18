"""Replay legacy Ridge XP/XPU with original masks, separately from safe forecasts."""
import argparse
import json
from pathlib import Path
import time

import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits

from download import NS, REV
from panel import read_panel, PANELS, add_har_season
from workshop_benchmark.bench import XP_COLS, U_COLS, transform, ridge_fit, HAR_LAGS, SEAS


def replay(panel):
    cfg = PANELS[panel]
    first = cfg['train_row_start'] - pd.Timedelta(days=2)
    stop = cfg['test_end'].ceil('D')
    frames, _ = read_panel(panel, cfg['names'], first, stop, 'rv', 15, reproduce=True)
    if panel == 'oct17':
        ref = pd.read_csv(NS/'workshop_benchmark/out/metrics_full.csv')
        ref = ref[ref.model == 'ridge'].pivot(index='tag', columns='set', values='mse')
        reference = 100*(ref.XPU/ref.XP-1)
    else:
        ref = pd.read_csv(NS/'peer_factor_robustness/out'/f'per_name_peer_{panel}.csv')
        reference = ref[ref.contrast == 'A_native'].set_index('name').rel_mse
        days = pd.read_csv(cfg['usable_csv'])
    rows = []
    for tag, df in frames.items():
        if panel == 'oct17':
            df = df.loc[cfg['train_row_start']:]
            y = df.fwd_rv_15m.to_numpy()
            cut = int(len(df)*.7)
            train, test = np.arange(cut-3), np.arange(cut, len(df))
        else:
            # Legacy peer_lib rebuilds HAR after filtering to usable days.
            keep = days.loc[days.name == tag, 'date']
            df = df[(df.index >= cfg['analysis_start']) &
                    df.index.strftime('%Y-%m-%d').isin(keep)]
            df = df.drop(columns=list(HAR_LAGS)+SEAS).join(add_har_season(df))
            y = df.y.to_numpy()
            train = np.flatnonzero((df.index >= cfg['train_row_start']) &
                                   (df.index < cfg['test_start']-pd.Timedelta('15min')) &
                                   np.isfinite(y))
            test = np.flatnonzero((df.index >= cfg['test_start']) & np.isfinite(y))
        row = dict(tag=tag, n_train=len(train), n_test=len(test),
                   first=df.index[test[0]], last=df.index[test[-1]])
        for name, cols in [('XP', XP_COLS), ('XPU', XP_COLS+U_COLS)]:
            x = transform(df, cols).to_numpy()
            pred = ridge_fit(x[train], y[train], x[test], 10.)
            row[name] = np.mean((pred-y[test])**2)
        row['pct'] = 100*(row['XPU']/row['XP']-1)
        row['archived_pct'] = reference.loc[tag]
        row['difference_pp'] = row['pct']-row['archived_pct']
        rows.append(row)
    return pd.DataFrame(rows)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('panel', choices=PANELS)
    ap.add_argument('output', type=Path)
    args = ap.parse_args()
    start = time.monotonic()
    with threadpool_limits(limits=1):
        results = replay(args.panel)
    args.output.mkdir(parents=True, exist_ok=False)
    results.to_csv(args.output/'legacy.csv', index=False)
    summary = dict(panel=args.panel, revision=REV, alpha=10, seconds=time.monotonic()-start,
                   equal_name=results.pct.mean(), pooled=100*(results.XPU.sum()/results.XP.sum()-1),
                   max_abs_diff_pp=results.difference_pp.abs().max(), rows=int(results.n_test.sum()))
    print(summary)
    (args.output/'config.json').write_text(json.dumps(summary, indent=2)+'\n')
