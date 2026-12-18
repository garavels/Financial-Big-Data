"""Low-memory projected reservoir download shared by all rolling panels."""
import argparse
import io
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys
import time
import urllib.request

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

NS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(NS))
from config import HF_BASE
from peer_factor_robustness.peer_lib import ORIG17, NEW9, JUNE15

REV = '62c3c9408a9bcac3de26227aa2d14018480ea4d8'
BASE = HF_BASE.removesuffix('main') + REV
ROOT = NS.parent / 'data' / 'rolling'
COLS = dict(fills=['coin', 'price', 'size', 'side', 'timestamp', 'trade_id',
                   'address', 'crossed'], books=['coin', 'time', 'bids', 'asks'])
PATH = dict(fills='fills_perp/xyz/fills_perp_xyz', books='orderbooks_perps/orderbooks_perps')


def read_range(url, start, end=None):
    span = f'{start}-{end}' if end is not None else f'-{start}'
    req = urllib.request.Request(url, headers={'Range': 'bytes=' + span})
    for attempt in range(5):
        try:
            with urllib.request.urlopen(req, timeout=65) as r:
                if r.status != 206:
                    raise IOError(f'Expected 206, got {r.status}')
                size = int(r.headers['Content-Range'].split('/')[-1])
                data = r.read()
                if len(data) != (end-start+1 if end is not None else min(size, start)):
                    raise IOError('short range')
                return data, size
        except Exception as err:
            if attempt == 4:
                raise IOError(f'Range request failed ({type(err).__name__})') from None
            time.sleep(2 ** attempt)


class ProjectedFile(io.RawIOBase):
    """Random-access reader backed by selected Parquet column chunks only."""
    def __init__(self, url, kind, coins, pool):
        # Resolve once per file, then issue ranges against the same CDN object.
        with urllib.request.urlopen(urllib.request.Request(url, method='HEAD'),
                                    timeout=60) as r:
            url = r.geturl()
        tail, self.size = read_range(url, 131072)
        meta = pq.read_metadata(io.BytesIO(tail))
        self.parts = {self.size-len(tail): tail, 0: b'PAR1'}
        self.pos = 0
        self.groups = []
        ranges = []
        for i in range(meta.num_row_groups):
            group = meta.row_group(i)
            s = group.column(0).statistics
            if s and s.has_min_max and not any(s.min <= c <= s.max for c in coins):
                continue
            self.groups.append(i)
            for j in range(meta.num_columns):
                col = group.column(j)
                if col.path_in_schema.split('.')[0] not in COLS[kind]:
                    continue
                start = col.dictionary_page_offset or col.data_page_offset
                stop = start + col.total_compressed_size
                if ranges and 0 <= start-ranges[-1][1] < 200000:
                    start = ranges.pop()[0]
                ranges.append((start, stop))
        def fetch(pair):
            start, stop = pair
            return start, read_range(url, start, stop-1)[0]
        self.parts.update(pool.map(fetch, ranges))

    def readable(self):
        return True

    def seekable(self):
        return True

    def seek(self, offset, whence=0):
        self.pos = [0, self.pos, self.size][whence] + offset
        return self.pos

    def tell(self):
        return self.pos

    def read(self, n=-1):
        end = self.size if n < 0 else min(self.size, self.pos+n)
        for start, data in self.parts.items():
            if start <= self.pos and end <= start+len(data):
                chunk = data[self.pos-start:end-start]
                self.pos = end
                return chunk
        raise IOError(f'Unrequested span {self.pos}..{end}')


def compact(batch, kind, coins):
    b = batch.filter(pc.is_in(batch.column('coin'), value_set=coins))
    if not len(b):
        return None
    if kind == 'fills':
        fields = {c: b.column(c) for c in COLS[kind]}
        for c in ['price', 'size']:
            fields[c] = fields[c].cast(pa.float64())
        return pa.table(fields)
    fields = {c: b.column(c) for c in ['coin', 'time']}
    for side in ['bid', 'ask']:
        lists = b.column(side+'s')
        lengths = pc.list_value_length(lists).fill_null(0).to_numpy()
        offsets = lists.offsets.to_numpy()[:-1]
        values = lists.values
        # Same top-five depth as extract._top_of_book, including short books.
        for field in ['px', 'sz']:
            v = values.field(field).cast(pa.float64()).to_numpy()
            fields[side+'_'+field] = np.r_[v, np.nan][np.where(lengths, offsets, -1)]
        fields[side+'_sz5'] = sum(np.r_[v, 0.][np.where(lengths > i, offsets+i, -1)]
                                 for i in range(5))
    return pa.table(fields)


def extract(day, kind, pool):
    out = ROOT / kind / f'{day}.parquet'
    if out.exists():
        return pq.read_metadata(out).num_rows
    out.parent.mkdir(exist_ok=True, parents=True)
    coins = ['xyz:'+n for n in (JUNE15 if day < '2026-07-02' else ORIG17 + NEW9)]
    rel = f'{PATH[kind]}_{day}.parquet'
    local = ROOT.parent / 'probe' / Path(rel).name
    src = local if local.exists() else ProjectedFile(BASE+'/'+rel, kind, coins, pool)
    p = pq.ParquetFile(src, pre_buffer=False)
    tmp = out.with_suffix('.partial')
    count = 0
    with pa.OSFile(str(tmp), 'wb') as dest:
        writer = None
        for b in p.iter_batches(32768, row_groups=getattr(src, 'groups', None),
                                columns=COLS[kind], use_threads=False):
            t = compact(b, kind, pa.array(coins))
            if t is not None:
                if writer is None:
                    writer = pq.ParquetWriter(dest, t.schema, compression='zstd')
                writer.write_table(t)
                count += len(t)
        if writer is None:
            raise ValueError(f'Empty {kind} on {day}')
        writer.close()
    tmp.replace(out)
    return count


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('first')
    ap.add_argument('last', help='inclusive UTC date')
    ap.add_argument('--workers', type=int, default=6)
    ap.add_argument('--kinds', nargs='+', choices=COLS, default=['books', 'fills'])
    args = ap.parse_args()
    failed = []
    with ThreadPoolExecutor(args.workers) as pool:
        for day in pd.date_range(args.first, args.last).strftime('%Y-%m-%d'):
            for kind in args.kinds:
                start = time.perf_counter()
                try:
                    n = extract(day, kind, pool)
                    print(day, kind, n, round(time.perf_counter()-start, 2), flush=True)
                except Exception as e:
                    print(day, kind, repr(e), flush=True)
                    failed.append((day, kind))
                    if len(failed) >= 4:
                        raise
    if failed:
        raise SystemExit(f'Rerun missing days: {failed}')


if __name__ == '__main__':
    main()
