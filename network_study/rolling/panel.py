"""Build complete-clock panels from the daily caches or the original Parquets."""
import numpy as np
import pandas as pd

from download import ROOT
from peer_factor_robustness.peer_lib import PANELS
from workshop_benchmark.bench import add_har_season
from analysis_common import Z_COLS
from features import BIN, rv_bins, targets


def labels(mid, bins, target, minutes):
    """Match features.targets endpoints but require all H+1 observed minutes.

    Quotes are indexed by floor(time, 1 min). The price indexed by e is
    observable at e+1 min, so the last label minute closes at e+H+1.
    """
    if minutes < 1 or target not in ('rv', 'ret'):
        raise ValueError('Invalid horizon or target')
    start = bins + BIN
    finish = start + pd.Timedelta(minutes=minutes)
    p = np.log(mid.where(mid > 0))
    if target == 'rv':
        y = p.diff().pow(2).rolling(minutes, min_periods=minutes).sum().pow(.5)
    else:
        y = (p - p.shift(minutes)).where(p.rolling(minutes+1).count() == minutes+1)
    return pd.DataFrame({'y': y.reindex(finish).to_numpy(),
                         'mature': finish + pd.Timedelta(minutes=1)}, index=bins)


def read_panel(panel, names, first, stop, target, minutes, network=False, legacy=False,
               reproduce=False):
    cfg = PANELS[panel]
    days = pd.date_range(first.normalize(), stop.ceil('D'), inclusive='left').strftime('%Y-%m-%d')
    bins = pd.date_range(first, stop, freq=BIN, inclusive='left')
    clock = pd.date_range(first, stop, freq='min', inclusive='left')
    if not len(days) or first != first.normalize() or stop != stop.normalize():
        raise ValueError('Cache bounds must be UTC midnights')
    if legacy:
        files = [cfg['feat_dir'].parent / 'books' / f'books_{day}.parquet' for day in days]
        if panel == 'june15':
            files = [f for f in files if f.name != 'books_2026-06-18.parquet' or f.exists()]
    else:
        files = [ROOT / 'books' / f'{d}.parquet' for d in days]
        if reproduce and panel == 'june15':
            files = [f for f in files if f.stem != '2026-06-18']
        # Keep the full time grid even across gaps and pre-listing periods.
        frames = [pd.read_parquet(ROOT / 'xu' / f'{d}.parquet',
                                  filters=[('tag', 'in', names)]) for d in days]
        xu = pd.concat(frames, ignore_index=True).set_index(['tag', 'bin']).sort_index()
        del frames
    if panel == 'june15' and stop == pd.Timestamp('2026-07-01', tz='UTC'):
        extra = (cfg['feat_dir'].parent / 'books' / 'books_2026-07-01.parquet'
                 if legacy else ROOT / 'books' / '2026-07-01.parquet')
        files.append(extra)
        clock = pd.date_range(first, stop + pd.Timedelta(days=1), freq='min', inclusive='left')
    mids = []
    for f in files:
        b = pd.read_parquet(f, columns=['coin', 'time', 'bid_px', 'ask_px'])
        b = b[(b.bid_px > 0) & (b.ask_px > 0)].sort_values('time', kind='stable')
        b['minute'] = pd.to_datetime(b.time, utc=True).dt.floor('min')
        b['mid'] = (b.bid_px + b.ask_px)/2
        mids.append(b.groupby(['minute', 'coin']).mid.last().unstack())
    wide = pd.concat(mids).reindex(clock)
    del mids
    data = {}
    peers = {}
    for tag in names:
        mid = wide['xyz:'+tag]
        if legacy:
            path = cfg['feat_dir'] / f'features_{tag}.parquet'
            df = pd.read_parquet(path).set_index('bin').reindex(bins)
            df = df.drop(columns=Z_COLS, errors='ignore')
        else:
            df = xu.loc[tag].reindex(bins)
            if reproduce and panel == 'june15':
                df.loc['2026-06-18', 'mid_last'] = np.nan
            last = df.mid_last.ffill()
            r = np.log(last / last.shift(1))
            df['x_ret'] = r.where(r.abs() <= .5).fillna(0)
            df['x_ret_lag1'] = df.x_ret.shift(1).fillna(0)
            prices = mid.ffill().dropna()
            grid = bins.append(pd.DatetimeIndex([stop]))
            df['x_rv'] = rv_bins(prices, grid)
            df['x_rv_lag1'] = df.x_rv.shift(1)
            if reproduce and panel == 'oct17':
                df['fwd_rv_15m'] = targets(prices, grid).fwd_rv_15m.values
        if network:
            paths = [ROOT / 'network' / tag / f'{d}.parquet' for d in days[1:]]
            # Only pre-listing gaps may be absent after warm-up.
            parts = []
            for path in paths:
                day = pd.Timestamp(path.stem, tz='UTC')
                if path.exists():
                    parts.append(pd.read_parquet(path))
                elif df.loc[day:day+pd.Timedelta(days=1)-BIN, 'x_ntrades'].notna().any():
                    if day != df.x_ntrades.first_valid_index().normalize():
                        raise FileNotFoundError(path)
            z = pd.concat(parts).set_index('bin')[Z_COLS]
            df = df.join(z)
        df['bin'] = bins
        scoring_mid = mid
        if panel == 'june15':
            # Restore the historical coverage mask, including forecasts on
            # June 17 whose labels would use the missing June 18 quotes.
            scoring_mid = mid.mask(mid.index.normalize() == pd.Timestamp('2026-06-18', tz='UTC'))
        df = df.join(add_har_season(df)).join(labels(scoring_mid, bins, target, minutes))
        # Forecast at close of [bin,bin+5m). Do not use day-end eligibility,
        # future quote coverage, or the target to form the peer predictors.
        observed = mid.notna().resample('5min').sum().reindex(bins).eq(5)
        df['available'] = observed & df.x_ntrades.notna()
        if network:
            df['available'] &= df.index.isin(z.index)
        peers[tag] = df.har_rv_15m.where(observed.rolling(3).sum().eq(3))
        if panel == 'june15':
            df.loc[bins.normalize() == pd.Timestamp('2026-06-18', tz='UTC'), 'y'] = np.nan
        data[tag] = df
    return data, pd.DataFrame(peers)
