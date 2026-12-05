"""Deterministic collector tests: fake WS script + fake REST, no network.

Covers: startup failure, repeated reconnect, quiet-vs-stale, silent-
interval gap, gap end == recovery time, inclusive candle ts, UTC
rollover, disk cap, clean shutdown, CLI test discovery.
"""
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import websocket  # noqa: E402
from hlcol import cli, config, core  # noqa: E402
from hlcol.collect import Collector  # noqa: E402
from hlcol.store import Store  # noqa: E402

NOW = core.now_ms()


def trade_msg(coin="xyz:NVDA", tid="1", t=None):
    return json.dumps({"channel": "trades", "data": [{
        "coin": coin, "side": "B", "px": "100.5", "sz": "1.0",
        "time": t or NOW, "hash": "0x1", "tid": tid,
        "users": ["0xaaa", "0xbbb"]}]})


def book_msg(coin="xyz:NVDA", t=None):
    return json.dumps({"channel": "l2Book", "data": {
        "coin": coin, "time": t or NOW,
        "levels": [[{"px": "100", "sz": "1", "n": 2}],
                   [{"px": "101", "sz": "1", "n": 3}]]}})


def sub_resp():
    return json.dumps({"channel": "subscriptionResponse",
                       "data": {"method": "subscribe"}})


class FakeWS:
    """Scripted websocket: recv() replays `script`, then raises
    WebSocketTimeoutException (with small sleep to avoid busy loop)."""

    def __init__(self, script):
        self.script = list(script)
        self._i = 0
        self.sent = []
        self.closed = False

    def send(self, m):
        self.sent.append(m)

    def settimeout(self, t):
        pass

    def close(self):
        self.closed = True

    def recv(self):
        if self._i < len(self.script):
            act = self.script[self._i]
            self._i += 1
            if isinstance(act, Exception):
                raise act
            return act
        time.sleep(0.1)
        raise websocket.WebSocketTimeoutException("idle")


def candle_rows(coin, n=3):
    """Closed 1m bars ending 2 min ago + one still-open bar."""
    now = core.now_ms()
    rows = []
    for i in range(n, 0, -1):
        t_open = now - (i + 1) * 60_000
        rows.append({"t": t_open, "T": t_open + 59_999, "o": "1",
                     "h": "2", "l": "0.5", "c": "1.5", "v": "10",
                     "n": 3})
    t_open = now - 30_000
    rows.append({"t": t_open, "T": t_open + 59_999, "o": "1",
                 "h": "2", "l": "0.5", "c": "1.5", "v": "1",
                 "n": 1})  # T > now? may be closed; either ok
    return rows


def make_collector(out, coins=("NVDA",), seconds=1.0, **kw):
    c = Collector(list(coins), out, seconds, book_sample=0.05,
                  candle_poll=0.2, verbose=False, **kw)
    c._rest_post = lambda payload: candle_rows(payload["req"]["coin"])
    return c


def read_kind(root, kind):
    import pandas as pd
    parts = sorted((Path(root) / kind).rglob("*.parquet"))
    if not parts:
        return pd.DataFrame()
    return pd.concat([pd.read_parquet(p) for p in parts],
                     ignore_index=True)


class TestReconnectGaps(unittest.TestCase):
    def test_startup_failure_then_recovery(self):
        out = tempfile.mkdtemp()
        ws_ok = FakeWS([sub_resp(), trade_msg(tid="t1"),
                        trade_msg(tid="t2")])
        calls = {"n": 0}

        def factory(url, timeout=20):
            calls["n"] += 1
            if calls["n"] == 1:
                raise ConnectionError("refused")
            return ws_ok

        with mock.patch("hlcol.collect.websocket.create_connection",
                        side_effect=factory):
            c = make_collector(out, seconds=3.0)
            summ = c.run()
        gaps = read_kind(out, "gap")
        self.assertEqual(len(gaps), 1)
        g = gaps.iloc[0]
        self.assertTrue(g["reason"].startswith("ws_connect_error"))
        self.assertLess(g["from_ms"], g["to_ms"])
        # gap ENDS at recovery (resubscribe), not at disconnect
        self.assertEqual(g["to_ms"], c.conn_since)
        self.assertLess(g["to_ms"] - g["from_ms"], 60_000)
        trades = read_kind(out, "trade")
        self.assertGreater(len(trades), 0)

    def test_repeated_reconnect_two_gaps(self):
        out = tempfile.mkdtemp()
        ws1 = FakeWS([sub_resp(), ConnectionError("boom")])
        ws2 = FakeWS([sub_resp(), ConnectionError("boom2")])
        ws3 = FakeWS([sub_resp(), trade_msg(tid="t9")])
        seq = iter([ws1, ws2, ws3])

        def factory(url, timeout=20):
            try:
                return next(seq)
            except StopIteration:
                return FakeWS([sub_resp()])

        with mock.patch("hlcol.collect.websocket.create_connection",
                        side_effect=factory):
            c = make_collector(out, seconds=6.0)
            c.run()
        gaps = read_kind(out, "gap")
        recv_gaps = gaps[gaps.reason.str.startswith("ws_recv_error")]
        self.assertEqual(len(recv_gaps), 2)
        for _, g in recv_gaps.iterrows():
            self.assertLess(g["from_ms"], g["to_ms"])
        # gap windows must not overlap healthy time (adjacent ok:
        # resubscribe->instant redisconnect is zero healthy uptime)
        self.assertLessEqual(recv_gaps.iloc[0]["to_ms"],
                             recv_gaps.iloc[1]["from_ms"])

    def test_silent_interval_is_gap_not_stale(self):
        out = tempfile.mkdtemp()
        # all coins quiet 200s (simulated), then a trade resumes
        c = make_collector(out, seconds=0.8)
        c.last_any_msg = core.now_ms() - 200_000
        c._dispatch(trade_msg(tid="after-silence"))
        c.store.flush_all()
        gaps = read_kind(out, "gap")
        self.assertEqual(len(gaps), 1)
        self.assertEqual(gaps.iloc[0]["reason"], "silent_interval")
        self.assertGreater(gaps.iloc[0]["dur_ms"], 120_000)

    def test_quiet_coin_is_stale_not_gap(self):
        out = tempfile.mkdtemp()
        # NVDA gets books; ZZZ never receives anything
        ws = FakeWS([sub_resp()] + [book_msg("xyz:NVDA")] * 5)
        with mock.patch("hlcol.collect.websocket.create_connection",
                        return_value=ws):
            c = make_collector(out, coins=("NVDA", "ZZZ"), seconds=1.0)
            c.run()
        gaps = read_kind(out, "gap")
        self.assertEqual(len(gaps), 0)          # quiet != gap
        health = read_kind(out, "health")
        self.assertTrue(len(health) > 0)
        last = health.iloc[-1]
        self.assertIn("ZZZ:never", last["stale_coins"])


class TestIntegrityAndStorage(unittest.TestCase):
    def test_inclusive_candle_and_utc_rollover(self):
        st = Store(tempfile.mkdtemp())
        base = 1_767_225_600_000  # 2026-01-01 00:00 UTC
        recs = [
            {"kind": "trade", "coin": "xyz:NVDA", "ts_ms": base - 1,
             "tid": "a"},
            {"kind": "book", "coin": "xyz:NVDA", "ts_ms": base + 1,
             "bids": [], "asks": []},
            {"kind": "candle", "coin": "xyz:NVDA", "t_open": base - 60_000,
             "t_close": base - 1, "closed": True},
            {"kind": "health", "ts_ms": base + 2},
            {"kind": "gap", "id": "gX", "from_ms": base - 5,
             "to_ms": base + 5},
        ]
        for i, r in enumerate(recs):
            st.add(r, f"k{i}:{r.get('ts_ms', r.get('t_open'))}")
        st.flush_all()
        dates = sorted(p.parent.name for p in st.root.rglob("*.parquet"))
        self.assertIn("date=2025-12-31", dates)
        self.assertIn("date=2026-01-01", dates)
        # every kind landed in exactly one partition
        kinds = {p.parent.parent.name for p in st.root.rglob("*.parquet")}
        self.assertEqual(kinds, {"trade", "book", "candle", "health",
                                 "gap"})

    def test_disk_cap_shutdown_writes_health(self):
        out = tempfile.mkdtemp()
        (Path(out) / "big.bin").write_bytes(b"x" * 500)
        c = Collector(["NVDA"], out, 0.8, book_sample=0.05,
                      candle_poll=0.2, verbose=False, max_bytes=100)
        c._rest_post = lambda p: candle_rows(p["req"]["coin"])
        ws = FakeWS([sub_resp(), trade_msg(tid="d1")])
        with mock.patch("hlcol.collect.websocket.create_connection",
                        return_value=ws):
            summ = c.run()          # must not raise
        self.assertTrue((Path(out) / "health.json").exists())
        self.assertIsInstance(summ, dict)

    def test_clean_shutdown_and_exit_zero(self):
        out = tempfile.mkdtemp()
        ws = FakeWS([sub_resp(), trade_msg(tid="s1"),
                     book_msg(), trade_msg(tid="s2")])
        with mock.patch("hlcol.collect.websocket.create_connection",
                        return_value=ws):
            c = make_collector(out, seconds=0.8)
            summ = c.run()
        self.assertEqual(summ["gaps"], 0)
        self.assertFalse(summ["gap_open_at_stop"] or
                         summ.get("_gap_open"))
        self.assertEqual(summ["buffered"],
                         {"trade": 0, "book": 0, "candle": 0,
                          "gap": 0, "health": 0})
        self.assertTrue((Path(out) / "health.json").exists())
        self.assertTrue((Path(out) / "heartbeat.json").exists())


class TestCli(unittest.TestCase):
    def test_test_subcommand_finds_tests(self):
        tdir = Path(cli.__file__).resolve().parents[1] / "tests"
        self.assertTrue((tdir / "test_core.py").exists())
        self.assertTrue((tdir / "test_collect.py").exists())
        # discovery actually loads tests (not an empty suite)
        suite = unittest.TestLoader().discover(str(tdir))
        self.assertGreater(suite.countTestCases(), 8)

    def test_lock_blocks_duplicate(self):
        out = tempfile.mkdtemp()
        lp = cli._acquire_lock(out)
        # second acquire with a LIVE pid (ours) must refuse
        with self.assertRaises(SystemExit) as cm:
            cli._acquire_lock(out)
        self.assertEqual(cm.exception.code, 3)
        cli._release_lock(lp)
        # after release, acquire succeeds
        lp2 = cli._acquire_lock(out)
        cli._release_lock(lp2)


if __name__ == "__main__":
    unittest.main()
