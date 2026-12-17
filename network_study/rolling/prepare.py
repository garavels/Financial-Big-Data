"""Prepare day-sized X/U and paired trades, retaining five-minute UTC bins."""
import argparse
import time

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
from download import ROOT, ORIG17, NEW9, JUNE15
import features as F


def save(frame, dest):
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix('.partial')
    frame.to_parquet(tmp, index=False, compression='zstd')
    tmp.replace(dest)


def prepare_day(day):
    dest = ROOT / 'xu' / f'{day}.parquet'
    if dest.exists():
        return
    start = pd.Timestamp(day, tz='UTC')
    grid = pd.date_range(start, periods=289, freq='5min')
    book = pd.read_parquet(ROOT / 'books' / f'{day}.parquet')
    book['time'] = pd.to_datetime(book.time, utc=True)
    book = book[(book.bid_px > 0) & (book.ask_px > 0)].sort_values('time', kind='stable')
    # Keep Arrow buffers compact. Materialize pandas objects for one name at a time.
    raw = pq.read_table(ROOT / 'fills' / f'{day}.parquet', use_threads=False)
    frames = []
    for tag in (JUNE15 if day < '2026-07-02' else ORIG17 + NEW9):
        coin = 'xyz:' + tag
        b = book[book.coin == coin]
        fills = raw.filter(pa.compute.equal(raw['coin'], coin)).to_pandas()
        if not len(b) and not len(fills):
            continue
        if not len(b) or not len(fills):
            print('Missing stream', day, tag, flush=True)
            continue
        fills = fills.sort_values('timestamp', kind='stable').reset_index(drop=True)
        if fills.timestamp.min() < start or fills.timestamp.max() >= grid[-1]:
            raise ValueError(f'Out-of-day fills: {day} {tag}')
        fills['notional'] = fills.price * fills['size']
        # Avoid many-to-many trade_id joins across times or assets.
        fills['trade_id'] = fills.groupby(['trade_id', 'timestamp'], sort=False).ngroup()
        tr = F.build_trades(fills, coin)
        if len(tr)*2 != len(fills) or tr.trade_id.duplicated().any() or tr.taker_side.isna().any():
            raise ValueError(f'Invalid pairs: {day} {tag}')
        save(tr[['timestamp', 'buy_addr', 'sell_addr', 'notional']],
             ROOT / 'trades' / tag / f'{day}.parquet')
        df = F.agg_xu(fills, tr, grid).merge(F.book_features(b, grid), on='bin')
        df['tag'] = tag
        frames.append(df.drop(columns=['px_first', 'px_last', 'x_rv', 'x_rv_lag1', 'x_ret']))
    save(pd.concat(frames, ignore_index=True), dest)


def build_network(tag, days):
    from graph import statistics
    # Include an extra hour for the first trailing window and edge persistence.
    prev = None
    for day in days:
        path = ROOT / 'trades' / tag / f'{day}.parquet'
        if not (ROOT/'xu'/f'{day}.parquet').exists():
            raise FileNotFoundError(f'Run prepare.py without --network for {day} first')
        if not path.exists():
            prev = None
            continue
        dest = ROOT / 'network' / tag / f'{day}.parquet'
        today = pd.read_parquet(path)
        start = pd.Timestamp(day, tz='UTC')
        if not dest.exists() and prev is not None:
            tr = pd.concat([prev, today], ignore_index=True)
            grid = pd.date_range(start - pd.Timedelta(hours=1), periods=301, freq='5min')
            z = F.network_features(tr, grid, chronological_codes=True, graph_stats=statistics)
            z['bin'] = grid[:-1]
            save(z.iloc[12:], dest)
        prev = today[today.timestamp >= start + pd.Timedelta(hours=23)].copy()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('first')
    ap.add_argument('last')
    ap.add_argument('--network', nargs='+', help='tags or all')
    ap.add_argument('--wait', type=int, default=0, help='maximum seconds per pending day')
    args = ap.parse_args()
    days = pd.date_range(args.first, args.last).strftime('%Y-%m-%d')
    if args.network:
        names = JUNE15 if args.first < '2026-07-02' else ORIG17 + NEW9
        for tag in (names if args.network == ['all'] else args.network):
            build_network(tag, days)
        return
    for day in days:
        start = time.monotonic()
        while not all((ROOT / stream / f'{day}.parquet').exists()
                      for stream in ['books', 'fills']) and time.monotonic()-start < args.wait:
            time.sleep(3)
        prepare_day(day)
        print(day, round(time.monotonic()-start, 2), flush=True)


if __name__ == '__main__':
    main()
