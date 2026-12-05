"""Bounded collector: WS trades+l2Book + REST closed candles.

Graceful reconnect with explicit gap records; stale-vs-gap separation;
per-name completeness counters; flush-on-timer; KeyboardInterrupt safe.
TEST/VALIDATION ONLY — not a deployment daemon.
"""
import json
import os
import threading
import time
import urllib.request

import websocket

from . import config, core
from .store import DiskLimit, Store


class Collector:
    def __init__(self, coins, out_dir, run_seconds,
                 book_sample=config.BOOK_SAMPLE_SEC,
                 candle_poll=config.CANDLE_POLL_SEC,
                 raw_dir=None, verbose=True,
                 ws_url=config.WS_URL, rest_url=config.REST_URL,
                 max_bytes=config.MAX_STORE_BYTES):
        self.coins = coins
        self.store = Store(out_dir, max_bytes=max_bytes)
        self.run_seconds = run_seconds
        self.book_sample = book_sample
        self.candle_poll = candle_poll
        self.ws_url = ws_url
        self.rest_url = rest_url
        self.raw_dir = raw_dir
        self.verbose = verbose
        self.stop = threading.Event()
        self.conn_since = core.now_ms()
        self.conn_started = self.conn_since   # for healthy-uptime check
        # gap bookkeeping: a gap OPENS at disconnect/silence start and
        # CLOSES at reconnect+resubscribe (or first msg after silence) —
        # never spans healthy connection time.
        self._gap_open = None      # {"from_ms": int, "reason": str}
        self.last_any_msg = 0
        self._last_health = 0
        self.n_gaps = 0
        # per-name state
        self.last_ws_msg = {c: 0 for c in coins}
        self.last_book = {c: 0 for c in coins}
        self.last_trade = {c: 0 for c in coins}
        self.n_trade = {c: 0 for c in coins}
        self.n_book = {c: 0 for c in coins}
        self.n_candle = {c: 0 for c in coins}
        self.n_bad = {c: 0 for c in coins}
        self.book_skip = {c: 0 for c in coins}
        self.candle_seen = set()   # dedup closed bars
        self.violations = {}
        self._book_last_write = {}

    # ---------------- WS loop ----------------
    def _open_gap(self, reason, frm=None):
        """Open (or extend-earliest) a gap record. Gap START = the
        disconnect/silence moment, NOT conn_since."""
        now = core.now_ms()
        if self._gap_open is None:
            self._gap_open = {"from_ms": frm if frm is not None else now,
                              "reason": reason}
        elif self.verbose:
            print(f"[gap] still open since "
                  f"{self._gap_open['from_ms']} ({reason})", flush=True)

    def _close_gap(self, to_ms):
        """Close open gap at recovery time (reconnect+resubscribe done,
        or first message after a silent interval)."""
        if self._gap_open is None:
            return
        g = self._gap_open
        self._gap_open = None
        self.n_gaps += 1
        dur = to_ms - g["from_ms"]
        rec = {"kind": "gap", "id": f"g{self.n_gaps}",
               "reason": g["reason"], "from_ms": g["from_ms"],
               "to_ms": to_ms, "dur_ms": dur, "ts_ms": to_ms,
               "long": dur > config.MAX_RECONNECT_GAP_SEC * 1000,
               "coins": self.coins, "conn_since": self.conn_since}
        self.store.add(rec, core.dedup_key(rec))
        if self.verbose:
            print(f"[gap] closed {g['reason']} "
                  f"{g['from_ms']}->{to_ms} ({dur/1000:.1f}s)", flush=True)

    def _ws_loop(self):
        backoff_i = 0
        while not self.stop.is_set():
            try:
                ws = websocket.create_connection(
                    self.ws_url, timeout=20)
                for c in self.coins:
                    for sub in ({"type": "trades", "coin": f"xyz:{c}"},
                                {"type": "l2Book", "coin": f"xyz:{c}"}):
                        ws.send(json.dumps(
                            {"method": "subscribe",
                             "subscription": sub}))
                        # HL closes the conn on subscribe bursts
                        # (verified live: 52 subs @100ms survives,
                        # instant burst reconnect-loops ~1.6s)
                        time.sleep(config.SUBSCRIBE_DELAY_SEC)
                # recovery point: subscriptions (re)sent -> close gap
                self.conn_since = core.now_ms()
                self.conn_started = self.conn_since
                self._close_gap(self.conn_since)
                backoff_i = 0
                ws.settimeout(config.PING_SEC)
                while not self.stop.is_set():
                    try:
                        raw = ws.recv()
                    except websocket.WebSocketTimeoutException:
                        ws.send(json.dumps({"method": "ping"}))
                        self._check_stale()
                        continue
                    except Exception as e:
                        self._open_gap(f"ws_recv_error:{type(e).__name__}")
                        break
                    self._dispatch(raw)
                try:
                    ws.close()
                except Exception:
                    pass
            except Exception as e:
                self._open_gap(f"ws_connect_error:{type(e).__name__}")
            if self.stop.is_set():
                break
            # 5s redial after a long healthy connection; else backoff
            uptime = core.now_ms() - self.conn_started
            if uptime > config.HEALTHY_CONN_SEC * 1000:
                delay = config.RECONNECT_DELAY_SEC
                backoff_i = 0
            else:
                delay = config.RECONNECT_BACKOFF[
                    min(backoff_i,
                        len(config.RECONNECT_BACKOFF) - 1)]
                backoff_i += 1
            self.stop.wait(delay)

    def _dispatch(self, raw: str):
        try:
            msg = json.loads(raw)
        except Exception:
            self.store.corrupt += 1
            return
        ch = msg.get("channel")
        data = msg.get("data")
        now = core.now_ms()
        # silent-interval detection: ALL coins quiet > WS_STALE_SEC then
        # a message resumes -> that silence is a data gap, not staleness.
        if self.last_any_msg and \
                now - self.last_any_msg > config.WS_STALE_SEC * 1000:
            self.n_gaps += 1
            rec = {"kind": "gap", "id": f"g{self.n_gaps}",
                   "reason": "silent_interval",
                   "from_ms": self.last_any_msg, "to_ms": now,
                   "dur_ms": now - self.last_any_msg, "ts_ms": now,
                   "long": (now - self.last_any_msg)
                   > config.MAX_RECONNECT_GAP_SEC * 1000,
                   "coins": self.coins, "conn_since": self.conn_since}
            self.store.add(rec, core.dedup_key(rec))
            if self.verbose:
                print(f"[gap] silent_interval "
                      f"{self.last_any_msg}->{now}", flush=True)
        self.last_any_msg = now
        # heartbeat on a timer even when messages never idle-timeout
        if now - self._last_health > config.PING_SEC * 1000:
            self._last_health = now
            self._check_stale()
        if ch == "trades" and isinstance(data, list):
            for t in data:
                coin = t.get("coin", "").split(":")[-1]
                rec = core.norm_trade(t, now)
                for v in core.integrity_check(rec, self.conn_since):
                    self.violations[v] = self.violations.get(v, 0) + 1
                self.store.add(rec, core.dedup_key(rec))
                self.last_ws_msg[coin] = now
                self.last_trade[coin] = now
                self.n_trade[coin] += 1
        elif ch == "l2Book" and isinstance(data, dict):
            coin = data.get("coin", "").split(":")[-1]
            last = self._book_last_write.get(coin, 0)
            if now - last < self.book_sample * 1000:
                self.book_skip[coin] += 1
                return
            self._book_last_write[coin] = now
            rec = core.norm_book(data.get("time", now),
                                 data.get("coin", coin),
                                 data.get("levels", []))
            for v in core.integrity_check(rec, self.conn_since):
                self.violations[v] = self.violations.get(v, 0) + 1
            self.store.add(rec, core.dedup_key(rec))
            self.last_ws_msg[coin] = now
            self.last_book[coin] = now
            self.n_book[coin] += 1
        elif ch == "candle":
            pass  # candles via REST poller (closed-bar authority)
        # subscriptionResponse / pong: ignore

    def _check_stale(self):
        now = core.now_ms()
        stale = [c for c in self.coins
                 if self.last_ws_msg[c] and
                 now - self.last_ws_msg[c] > config.WS_STALE_SEC * 1000]
        never = [c for c in self.coins if not self.last_ws_msg[c]]
        # record health snapshot (not per-msg to bound volume)
        rec = {"kind": "health", "ts_ms": now,
               "stale_coins": stale + [f"{c}:never" for c in never],
               "n_trade": dict(self.n_trade), "n_book": dict(self.n_book)}
        self.store.add(rec, f"health:{now}")
        # heartbeat file for live monitoring (safe aggregates only)
        try:
            hb = {"ts_ms": now, "run_id": self.store.run_id,
                  "n_trade_total": sum(self.n_trade.values()),
                  "n_book_total": sum(self.n_book.values()),
                  "n_gaps": self.n_gaps,
                  "stale_coins": rec["stale_coins"]}
            hp = self.store.root / "heartbeat.json"
            tmp = hp.with_suffix(".tmp")
            tmp.write_text(json.dumps(hb))
            os.replace(tmp, hp)
        except Exception:
            pass

    # ---------------- REST candle loop ----------------
    def _rest_post(self, payload: dict):
        req = urllib.request.Request(
            self.rest_url, data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.load(r)

    def _candle_loop(self):
        while not self.stop.is_set():
            now = core.now_ms()
            for c in self.coins:
                try:
                    rows = self._rest_post({
                        "type": "candleSnapshot",
                        "req": {"coin": f"xyz:{c}", "interval": "1m",
                                "startTime": now - config.CANDLE_LOOKBACK
                                * 60_000, "endTime": now}})
                except Exception:
                    continue
                for row in rows or []:
                    rec = core.norm_candle(row, f"xyz:{c}", now)
                    if not rec["closed"]:
                        continue            # recovery: closed bars only
                    key = f"candle:{rec['coin']}:{rec['t_open']}"
                    if key in self.candle_seen:
                        continue
                    self.candle_seen.add(key)
                    for v in core.integrity_check(rec, self.conn_since):
                        self.violations[v] = self.violations.get(v, 0) + 1
                    self.store.add(rec, core.dedup_key(rec))
                    self.n_candle[c] += 1
            self.stop.wait(self.candle_poll)

    # ---------------- run ----------------
    def run(self):
        t_ws = threading.Thread(target=self._ws_loop, daemon=True)
        t_ca = threading.Thread(target=self._candle_loop, daemon=True)
        t_ws.start(); t_ca.start()
        try:
            self.stop.wait(self.run_seconds)
        except KeyboardInterrupt:
            pass
        self.stop.set()
        time.sleep(1.5)          # let threads hit safe points
        try:
            self.store.flush_all()
        except DiskLimit as e:
            print(f"DISK LIMIT: {e}", flush=True)
        summary = self.store.health_summary()
        summary.update({
            "coins": self.coins, "run_seconds": self.run_seconds,
            "n_candle": self.n_candle, "violations": self.violations,
            "gaps": self.n_gaps,
            "gap_open_at_stop": bool(self._gap_open),
            "last_trade_age_s": {c: round((core.now_ms()
                                           - self.last_trade[c]) / 1000, 1)
                                 for c in self.coins},
            "book_skipped_throttle": self.book_skip,
        })
        hp = self.store.root / "health.json"
        hp.write_text(json.dumps(summary, indent=2))
        if self.verbose:
            print(json.dumps(summary, indent=2)[:3000], flush=True)
        return summary
