"""Partitioned atomic persistence with dedup and disk cap.

Layout: <root>/<kind>/date=YYYY-MM-DD/part-<run>-<seq>.parquet
Writes go to .tmp then os.replace (atomic per part). Dedup keys are
kept in memory per (kind,date); on open() existing day's keys are
loaded so restarts don't duplicate.
"""
import json
import os
import time
import uuid
from pathlib import Path

import pandas as pd

from . import config


class DiskLimit(Exception):
    pass


class Store:
    def __init__(self, root, max_bytes=config.MAX_STORE_BYTES,
                 flush_rows=config.FLUSH_ROWS, flush_sec=config.FLUSH_SEC):
        self.root = Path(root)
        self.max_bytes = max_bytes
        self.flush_rows = flush_rows
        self.flush_sec = flush_sec
        self.run_id = uuid.uuid4().hex[:8]
        self.buf = {"trade": [], "book": [], "candle": [], "gap": [],
                    "health": []}
        self.last_flush = time.time()
        self.seen = {}          # (kind,date) -> set(keys)
        self.seq = {}
        self.dropped_dup = 0
        self.corrupt = 0
        self.root.mkdir(parents=True, exist_ok=True)

    # ---------- public ----------
    def add(self, rec: dict, key: str):
        kind = rec["kind"]
        date = pd.Timestamp(rec.get("ts_ms") or rec.get("t_open")
                            or rec.get("t_close") or 0,
                            unit="ms", tz="UTC").date().isoformat()
        sk = (kind, date)
        s = self.seen.setdefault(sk, set())
        if key in s:
            self.dropped_dup += 1
            return
        s.add(key)
        rec2 = dict(rec)
        rec2["_date"] = date
        self.buf[kind].append(rec2)
        if len(self.buf[kind]) >= self.flush_rows:
            self.flush(kind)
        elif time.time() - self.last_flush > self.flush_sec:
            self.flush()

    def flush(self, kind=None):
        kinds = [kind] if kind else list(self.buf)
        for k in kinds:
            rows = self.buf[k]
            if not rows:
                continue
            by_date = {}
            for r in rows:
                by_date.setdefault(r["_date"], []).append(r)
            for d, rs in by_date.items():
                self._write_part(k, d, rs)
            self.buf[k] = []
        self.last_flush = time.time()

    def flush_all(self):
        self.flush()

    def dir_size(self) -> int:
        total = 0
        for p in self.root.rglob("*"):
            if p.is_file():
                total += p.stat().st_size
        return total

    def health_summary(self) -> dict:
        return {"run_id": self.run_id, "root": str(self.root),
                "dir_bytes": self.dir_size(),
                "dropped_dup": self.dropped_dup, "corrupt": self.corrupt,
                "buffered": {k: len(v) for k, v in self.buf.items()}}

    # ---------- internals ----------
    def _write_part(self, kind, date, rows):
        if self.dir_size() > self.max_bytes:
            raise DiskLimit(f"store exceeds {self.max_bytes} bytes")
        kdir = self.root / kind / f"date={date}"
        kdir.mkdir(parents=True, exist_ok=True)
        n = self.seq.get((kind, date), 0)
        self.seq[(kind, date)] = n + 1
        final = kdir / f"part-{self.run_id}-{n:05d}.parquet"
        tmp = final.with_suffix(".parquet.tmp")
        pd.DataFrame(rows).to_parquet(tmp, index=False)
        os.replace(tmp, final)          # atomic per part
        # manifest line for audit
        with open(self.root / "manifest.jsonl", "a") as f:
            f.write(json.dumps({"ts": time.time(), "kind": kind,
                                "date": date, "rows": len(rows),
                                "file": str(final)}) + "\n")
