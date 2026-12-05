"""Extract xyz:NVDA/TSLA/GOOGL rows from the Hydromancer Hyperliquid reservoir.

Reads parquet files remotely via fsspec+pyarrow range requests, projecting only
the needed columns, filters to the three target coins, and writes compact
per-day parquet files under data/clean/hyperliquid/.

Sources:
  fills_perp/xyz/fills_perp_xyz_<date>.parquet   (trade-level fills, both sides)
  candles_1m/candles_1m_<date>.parquet           (1-min OHLCV)
  orderbooks_perps/orderbooks_perps_<date>.parquet (top-20 book snapshots)

For order books we keep only top-of-book fields plus a top-5 depth aggregate.
"""
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, timedelta
from pathlib import Path

import fsspec
import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).resolve().parent))
from config import (ANALYSIS_END, ANALYSIS_START, BOOK_COLS, CANDLE_COLS,
                    COINS, DATA, FILL_COLS, HF_BASE, WARMUP_DAYS)

fs = fsspec.filesystem("https")
COIN_SET = pa.array(COINS)


def daterange(d0: str, d1: str):
    a, b = date.fromisoformat(d0), date.fromisoformat(d1)
    while a <= b:
        yield a.isoformat()
        a += timedelta(days=1)


def all_dates():
    start = date.fromisoformat(ANALYSIS_START) - timedelta(days=WARMUP_DAYS)
    return list(daterange(start.isoformat(), ANALYSIS_END))


def read_remote_parquet(url: str, columns: list[str]):
    """Yield (row_group_index, table) for a remote parquet file."""
    with fs.open(url) as f:
        pf = pq.ParquetFile(f)
        for i in range(pf.num_row_groups):
            yield i, pf.read_row_group(i, columns=columns)


def filter_coins(table: pa.Table) -> pa.Table:
    mask = pc.is_in(table.column("coin"), value_set=COIN_SET)
    return table.filter(mask)


def process_fills(d: str) -> str:
    url = f"{HF_BASE}/fills_perp/xyz/fills_perp_xyz_{d}.parquet"
    out = DATA / "fills" / f"fills_{d}.parquet"
    out.parent.mkdir(parents=True, exist_ok=True)
    parts = []
    n_raw = n_keep = 0
    for _, t in read_remote_parquet(url, FILL_COLS):
        n_raw += t.num_rows
        sub = filter_coins(t)
        n_keep += sub.num_rows
        if sub.num_rows:
            parts.append(sub)
    if not parts:
        return f"{d}: fills EMPTY ({n_raw} raw rows)"
    tab = pa.concat_tables(parts)
    df = tab.to_pandas()
    # compact dtypes
    df["price"] = df["price"].astype("float64")
    df["size"] = df["size"].astype("float64")
    df["start_position"] = df["start_position"].astype("float64")
    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
    df["notional"] = df["price"] * df["size"]
    df["date"] = d
    df.to_parquet(out, index=False)
    return f"{d}: fills {n_keep}/{n_raw} rows -> {out.name}"


def process_candles(d: str) -> str:
    url = f"{HF_BASE}/candles_1m/candles_1m_{d}.parquet"
    out = DATA / "candles" / f"candles_{d}.parquet"
    out.parent.mkdir(parents=True, exist_ok=True)
    parts = []
    for _, t in read_remote_parquet(url, CANDLE_COLS):
        sub = filter_coins(t)
        if sub.num_rows:
            parts.append(sub)
    if not parts:
        return f"{d}: candles EMPTY"
    df = pa.concat_tables(parts).to_pandas()
    for c in ["open", "high", "low", "close", "volume"]:
        df[c] = df[c].astype("float64")
    df["minute"] = pd.to_datetime(df["minute"], utc=True)
    df["date"] = d
    df.to_parquet(out, index=False)
    return f"{d}: candles {len(df)} rows"


def _top_of_book(bids, asks):
    """Extract best bid/ask and top-5 depth from list-of-struct columns."""
    b = list(bids) if bids is not None else []
    a = list(asks) if asks is not None else []
    bp = float(b[0]["px"]) if b else np.nan
    bs = float(b[0]["sz"]) if b else np.nan
    ap = float(a[0]["px"]) if a else np.nan
    asz = float(a[0]["sz"]) if a else np.nan
    b5 = sum(float(x["sz"]) for x in b[:5])
    a5 = sum(float(x["sz"]) for x in a[:5])
    return bp, bs, ap, asz, b5, a5


def process_books(d: str) -> str:
    url = f"{HF_BASE}/orderbooks_perps/orderbooks_perps_{d}.parquet"
    out = DATA / "books" / f"books_{d}.parquet"
    out.parent.mkdir(parents=True, exist_ok=True)
    parts = []
    for _, t in read_remote_parquet(url, BOOK_COLS):
        sub = filter_coins(t)
        if sub.num_rows:
            parts.append(sub)
    if not parts:
        return f"{d}: books EMPTY"
    df = pa.concat_tables(parts).to_pandas()
    rows = df.apply(lambda r: _top_of_book(r["bids"], r["asks"]), axis=1,
                    result_type="expand")
    rows.columns = ["bid_px", "bid_sz", "ask_px", "ask_sz", "bid_sz5", "ask_sz5"]
    out_df = pd.concat([df[["coin", "time"]].reset_index(drop=True),
                        rows.reset_index(drop=True)], axis=1)
    out_df["time"] = pd.to_datetime(out_df["time"], utc=True)
    out_df["date"] = d
    out_df.to_parquet(out, index=False)
    return f"{d}: books {len(out_df)} rows"


PROCESSORS = {"fills": process_fills, "candles": process_candles,
              "books": process_books}


def main(which: str = "all", workers: int = 6):
    dates = all_dates()
    jobs = []
    kinds = ["fills", "candles", "books"] if which == "all" else [which]
    for d in dates:
        for k in kinds:
            jobs.append((k, d))
    t0 = time.time()
    done = 0
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(PROCESSORS[k], d): (k, d) for k, d in jobs}
        for fut in as_completed(futs):
            k, d = futs[fut]
            try:
                msg = fut.result()
            except Exception as e:  # noqa: BLE001
                msg = f"{d} {k}: ERROR {type(e).__name__}: {e}"
            print(f"[{time.time()-t0:7.1f}s] {msg}", flush=True)
            done += 1
    print(f"finished {done} jobs in {time.time()-t0:.0f}s")


if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    workers = int(sys.argv[2]) if len(sys.argv) > 2 else 6
    main(which, workers)
