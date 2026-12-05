"""Lightweight probe: schema + coin presence for early dates.

Opens remote parquet FOOTERS only (range requests), then reads just
the `coin` column of fills files for two representative dates to list
which xyz coins exist. No bulk download.
"""
import sys
import time
from pathlib import Path

import fsspec
import pyarrow.parquet as pq

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from config import COINS, HF_BASE  # noqa: E402

fs = fsspec.filesystem("https")
CONFIGS = {
    "fills": f"{HF_BASE}/fills_perp/xyz/fills_perp_xyz_{{d}}.parquet",
    "books": f"{HF_BASE}/orderbooks_perps/orderbooks_perps_{{d}}.parquet",
    "candles": f"{HF_BASE}/candles_1m/candles_1m_{{d}}.parquet",
}
DATES = ["2026-04-29", "2026-06-15"]


def main():
    rows = []
    for kind, tmpl in CONFIGS.items():
        for d in DATES:
            url = tmpl.format(d=d)
            t0 = time.time()
            try:
                with fs.open(url) as f:
                    pf = pq.ParquetFile(f)
                    cols = pf.schema_arrow.names
                    nrg = pf.metadata.num_rows
                    nbytes = pf.metadata.serialized_size
                rows.append({"kind": kind, "date": d, "ok": True,
                             "n_rows": int(nrg),
                             "n_row_groups": pf.num_row_groups,
                             "cols": ",".join(cols[:20]),
                             "secs": round(time.time() - t0, 1)})
                print(f"{kind} {d}: rows={nrg} rgs={pf.num_row_groups} "
                      f"cols={cols[:8]}... ({time.time()-t0:.0f}s)",
                      flush=True)
            except Exception as e:
                rows.append({"kind": kind, "date": d, "ok": False,
                             "err": f"{type(e).__name__}: {e}"})
                print(f"{kind} {d}: FAIL {e}", flush=True)
    # coin presence: read ONLY coin column of fills files
    for d in DATES:
        url = CONFIGS["fills"].format(d=d)
        t0 = time.time()
        try:
            with fs.open(url) as f:
                pf = pq.ParquetFile(f)
                tabs = [pf.read_row_group(i, columns=["coin"])
                        for i in range(pf.num_row_groups)]
            import pyarrow as pa
            coins = pa.concat_tables(tabs).column("coin") \
                .to_pandas().unique().tolist()
            xyz = sorted(c for c in coins if str(c).startswith("xyz:"))
            have = [c for c in COINS if c in xyz]
            missing = [c for c in COINS if c not in xyz]
            rows.append({"kind": "fills_coins", "date": d, "ok": True,
                         "n_xyz": len(xyz), "orig17_present":
                         ",".join(have), "orig17_missing":
                         ",".join(missing)})
            print(f"fills {d}: {len(xyz)} xyz coins; orig17 present "
                  f"{len(have)}/17 missing={missing} "
                  f"({time.time()-t0:.0f}s)", flush=True)
        except Exception as e:
            print(f"fills {d} coin scan FAIL {e}", flush=True)
            rows.append({"kind": "fills_coins", "date": d,
                         "ok": False, "err": str(e)[:120]})
    import pandas as pd
    pd.DataFrame(rows).to_csv(HERE / "probe_early.csv", index=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
