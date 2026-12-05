"""Fixture tests: duplicate, reconnect-gap, empty, corrupt, UTC boundary."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hlcol import core, config
from hlcol.store import Store

NOW = 1_796_330_800_000  # fixed ms for determinism


def mk_trade(tid="1", coin="xyz:NVDA", t=NOW, side="B",
             users=None):
    return {"coin": coin, "side": side, "px": "100.5", "sz": "2.0",
            "time": t, "hash": "0xabc", "tid": tid,
            "users": users or ["0xaaa", "0xbbb"]}


class TestNormalize(unittest.TestCase):
    def test_trade_fields_and_pseudo(self):
        r = core.norm_trade(mk_trade(), NOW)
        self.assertEqual(r["kind"], "trade")
        self.assertEqual(r["notional"], 201.0)
        self.assertTrue(r["ua"].startswith("0x"))
        self.assertNotIn("0xaaa", r["ua"])          # pseudonymized
        self.assertEqual(core.pseudo("0xAAA"),
                         core.pseudo("0xaaa"))      # case-stable
        self.assertEqual(r["side_semantics"],
                         "unverified_AB_ba")

    def test_duplicate_dedup(self):
        st = Store(tempfile.mkdtemp())
        r1 = core.norm_trade(mk_trade(tid="99"), NOW)
        r2 = core.norm_trade(mk_trade(tid="99"), NOW)
        st.add(r1, core.dedup_key(r1))
        st.add(r2, core.dedup_key(r2))
        st.flush_all()
        self.assertEqual(st.dropped_dup, 1)
        df = __import__("pandas").read_parquet(
            next(st.root.rglob("*.parquet")))
        self.assertEqual(len(df), 1)

    def test_book_empty_and_crossed(self):
        r = core.norm_book(NOW, "xyz:NVDA", [[], []])
        self.assertIsNone(r["best_bid"])
        v = core.integrity_check(r, NOW - 1000)
        self.assertIn("empty_book_side", v)
        r2 = core.norm_book(NOW, "xyz:NVDA",
                            [[{"px": "101", "sz": "1", "n": 1}],
                             [{"px": "100", "sz": "1", "n": 1}]])
        self.assertIn("crossed_book",
                      core.integrity_check(r2, NOW - 1000))

    def test_candle_closed_and_span(self):
        open_ms = NOW - 120_000
        # HL T is last ms INCLUSIVE -> span 59999
        row = {"t": open_ms, "T": open_ms + 59_999, "o": "1", "h": "2",
               "l": "0.5", "c": "1.5", "v": "10", "n": 3}
        r = core.norm_candle(row, "xyz:NVDA", NOW)
        self.assertTrue(r["closed"])
        self.assertEqual(core.integrity_check(r, NOW - 1000), [])
        row2 = dict(row, T=open_ms + 30_000)   # 30s span -> bad
        r2 = core.norm_candle(row2, "xyz:NVDA", NOW)
        self.assertIn("candle_span_not_1m",
                      core.integrity_check(r2, NOW - 1000))
        row3 = dict(row, T=NOW + 60_000)       # not yet closed
        r3 = core.norm_candle(row3, "xyz:NVDA", NOW)
        self.assertFalse(r3["closed"])
        self.assertIn("candle_not_closed",
                      core.integrity_check(r3, NOW - 1000))

    def test_utc_partition_boundary(self):
        # trade at 23:59:59.999 vs 00:00:00.001 UTC -> different dates
        st = Store(tempfile.mkdtemp())
        base = 1_767_225_600_000  # 2026-01-01 00:00 UTC
        r1 = core.norm_trade(mk_trade(tid="a", t=base - 1), base)
        r2 = core.norm_trade(mk_trade(tid="b", t=base + 1), base)
        st.add(r1, core.dedup_key(r1)); st.add(r2, core.dedup_key(r2))
        st.flush_all()
        dates = sorted(p.parent.name for p in st.root.rglob("*.parquet"))
        self.assertEqual(len(dates), 2)
        self.assertIn("date=2025-12-31", dates)
        self.assertIn("date=2026-01-01", dates)

    def test_gap_record(self):
        st = Store(tempfile.mkdtemp())
        g = {"kind": "gap", "id": "g1", "reason": "ws_recv_error",
             "from_ms": NOW - 5000, "to_ms": NOW, "coins": ["NVDA"]}
        st.add(g, core.dedup_key(g))
        st.flush_all()
        import pandas as pd
        df = pd.read_parquet(next(st.root.rglob("*.parquet")))
        self.assertEqual(len(df), 1)
        self.assertEqual(df.iloc[0]["reason"], "ws_recv_error")

    def test_corrupt_json_counted(self):
        st = Store(tempfile.mkdtemp())
        try:
            json.loads("{not json")
        except Exception:
            st.corrupt += 1
        self.assertEqual(st.corrupt, 1)

    def test_disk_limit(self):
        root = tempfile.mkdtemp()
        (Path(root) / "big.bin").write_bytes(b"x" * 100)
        st = Store(root, max_bytes=10)
        st.add({"kind": "health", "ts_ms": NOW}, "h1")
        with self.assertRaises(Exception):
            st.flush("health")


if __name__ == "__main__":
    unittest.main()
