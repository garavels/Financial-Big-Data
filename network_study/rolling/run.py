"""Run static, rolling and expanding benchmarks without touching the historical outputs."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from importlib.metadata import version
import os
from pathlib import Path
import platform
import time

os.environ.setdefault('OMP_NUM_THREADS', '1')
os.environ.setdefault('OPENBLAS_NUM_THREADS', '1')
import pandas as pd
import psutil
from threadpoolctl import threadpool_limits

from download import REV
from panel import read_panel, PANELS
from engine import Plan, forecast
from workshop_benchmark.bench import HGB_PARAMS
from metrics import summarize, chart


def utc(d):
    return pd.to_datetime(d, utc=True)


def fit_contract(frame, wide, name, plan):
    with threadpool_limits(limits=1):
        return forecast(frame, wide, name, plan)


def main():
    start = time.monotonic()
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('panel', choices=PANELS)
    ap.add_argument('output', type=Path, help='new directory only')
    ap.add_argument('--tags', nargs='+')
    ap.add_argument('--target', choices=['rv', 'ret'], default='rv')
    ap.add_argument('--minutes', type=int)
    ap.add_argument('--first', type=utc, help='first cached UTC date including warmup')
    ap.add_argument('--start', type=utc, help='first test bin in UTC')
    ap.add_argument('--stop', type=utc, help='exclusive UTC end')
    ap.add_argument('--window', default='28D')
    ap.add_argument('--every', default='7D')
    ap.add_argument('--modes', nargs='+', default=['static', 'rolling'],
                    choices=['static', 'rolling', 'expanding'])
    ap.add_argument('--models', nargs='+', default=['ridge'], choices=['ridge', 'hgb'])
    ap.add_argument('--tree-specs', nargs='+', default=[],
                    help='restrict costly tree runs to e.g. XPF XPUF')
    ap.add_argument('--freeze-tree-grid', action='store_true',
                    help='tune at first calibration per mode, refit trees at every cutoff')
    ap.add_argument('--workshop-hgb', action='store_true',
                    help='use the fixed 200-iteration workshop tree instead of the tuned grid')
    ap.add_argument('--alphas', nargs='+', type=float, default=[1., 10., 100.])
    ap.add_argument('--network', action='store_true')
    ap.add_argument('--peer', action='store_true')
    ap.add_argument('--legacy-cache', action='store_true', help='read original features and books')
    ap.add_argument('--block', type=int, default=3)
    ap.add_argument('--reps', type=int, default=1000)
    ap.add_argument('--jobs', type=int, default=1, help='parallel contracts for expensive trees')
    args = ap.parse_args()
    cfg = PANELS[args.panel]
    names = args.tags or cfg['names']
    if not set(names) <= set(cfg['names']) or len(set(names)) != len(names):
        ap.error('Expected unique names from selected panel')
    if args.minutes is None:
        args.minutes = 15 if args.target == 'rv' else 5
    variants = {s+f for s in (['XP', 'XPU', 'XPZ'] if args.network else ['XP', 'XPU'])
                for f in (['', 'F'] if args.peer else [''])}
    if not set(args.tree_specs) <= variants:
        ap.error('Requested tree variant requires --peer or --network, or is unknown')
    args.first = args.first or cfg['train_row_start']-pd.Timedelta(days=2)
    args.start = args.start or cfg['test_start']
    args.stop = args.stop or cfg['test_end'].ceil('D')
    earliest = max(args.first+pd.Timedelta(days=1), cfg['train_row_start'])
    plan = Plan(earliest, args.start, args.stop, pd.Timedelta(args.window),
                pd.Timedelta(args.every), tuple(args.modes), tuple(args.models),
                tuple(args.alphas), args.network, args.peer, tuple(args.tree_specs),
                args.freeze_tree_grid, args.workshop_hgb)
    if min(args.block, args.reps, args.minutes, args.jobs) < 1:
        ap.error('Expected positive block length, horizon, worker and resample counts')
    if args.output.exists():
        ap.error('Output exists. Choose a new directory.')
    cache_end = args.stop.ceil('D')
    data, wide = read_panel(args.panel, names, args.first, cache_end, args.target,
                            args.minutes, args.network, args.legacy_cache)
    proc = psutil.Process()
    rss = proc.memory_info().rss
    preds, logs = [], []
    pool = ProcessPoolExecutor(args.jobs) if args.jobs > 1 else None
    try:
        work = [pool.submit(fit_contract, data.pop(n), wide, n, plan)
                for n in names] if pool else [None]*len(names)
        for name, future in zip(names, work):
            pred, log = (future.result() if future else
                         fit_contract(data.pop(name), wide, name, plan))
            print(name, len(pred), round(time.monotonic()-start, 1), flush=True)
            preds.append(pred)
            logs.append(log)
            rss = max(rss, proc.memory_info().rss +
                      sum(c.memory_info().rss for c in proc.children() if c.is_running()))
    finally:
        if pool:
            pool.shutdown(cancel_futures=True)
    with threadpool_limits(limits=1):
        p = pd.concat(preds, ignore_index=True)
        scores, table, detail, overlap = summarize(p, args.block, args.reps)
    dest = args.output
    dest.mkdir(parents=True, exist_ok=False)
    scores.to_csv(dest/'scores.csv', index=False)
    table.to_csv(dest/'contrasts.csv', index=False)
    detail.to_csv(dest/'by_name.csv', index=False)
    if not overlap.empty:
        overlap.to_csv(dest/'pca_overlap.csv', index=False)
    pd.concat(logs, ignore_index=True).to_csv(dest/'calibrations.csv', index=False)
    p.to_parquet(dest/'predictions.parquet', index=False)
    if not table.empty:
        chart(table, f'{args.panel}   /   {args.target} {args.minutes} min   /   '
              f'{len(names)} contracts   /   {p.bin.dt.normalize().nunique()} UTC days',
              dest/'contrasts.png')
        print(table[table.aggregation == 'equal_name'].round(4).to_string(index=False))
    info = dict(vars(args), tags=names, train_start=earliest, python=platform.python_version(),
                reservoir_revision=None if args.legacy_cache else REV, seed=7,
                tree_seed=HGB_PARAMS['random_state'] if args.workshop_hgb else 0,
                workshop_params=HGB_PARAMS if args.workshop_hgb else None,
                versions={k: version(k) for k in ['numpy', 'pandas', 'pyarrow', 'scipy',
                                                 'scikit-learn', 'matplotlib']},
                rows=len(p), grid_rows=len(wide)*len(names), first_bin=p.bin.min(),
                last_bin=p.bin.max(), seconds=time.monotonic()-start,
                peak_or_sampled_rss_mb=max(rss, getattr(proc.memory_info(), 'peak_wset', 0))/1e6,
                predictions_bytes=(dest/'predictions.parquet').stat().st_size)
    (dest/'config.json').write_text(json.dumps(info, indent=2, default=str)+'\n', encoding='utf-8')


if __name__ == '__main__':
    main()
