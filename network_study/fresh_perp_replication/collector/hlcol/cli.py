"""CLI: collect | smoke | validate | health | test.

TEST ONLY — bounded runs, no daemon, no scheduling.
"""
import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hlcol import config
from hlcol.collect import Collector
from hlcol.store import Store

BASE = Path(__file__).resolve().parent
RAW = BASE / "raw"


def _coins(arg):
    if not arg or arg.strip().lower() in ("all", "*"):
        return config.COINS
    return [c.strip().upper() for c in arg.split(",") if c.strip()]


def _lock_path(out):
    return Path(out) / config.LOCK_NAME


def _pid_alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except (ProcessLookupError, OverflowError, ValueError):
        return False
    except PermissionError:
        return True


def _acquire_lock(out):
    """Prevent duplicate runs on the same output dir. Returns lock path
    or exits nonzero if a live process holds it."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    lp = _lock_path(out)
    if lp.exists():
        try:
            old = json.loads(lp.read_text())
            pid = int(old.get("pid", -1))
        except Exception:
            pid = -1
        if pid > 0 and _pid_alive(pid):
            print(f"REFUSE: {lp} held by live pid {pid} "
                  f"(started {old.get('started_utc')})", flush=True)
            sys.exit(3)
        print(f"[lock] stale lock from pid {pid} -> taking over",
              flush=True)
    rec = {"pid": os.getpid(),
           "started_utc": datetime.now(timezone.utc).isoformat(),
           "argv": sys.argv}
    lp.write_text(json.dumps(rec, indent=2))
    return lp


def _release_lock(lp):
    try:
        lp.unlink(missing_ok=True)
    except Exception:
        pass


def cmd_collect(a):
    coins = _coins(a.coins)
    unknown = [c for c in coins if c not in config.COINS]
    if unknown:
        print(f"[warn] coins not in config.COINS universe: {unknown}",
              flush=True)
    out = Path(a.out) if a.out else RAW / "run"
    lp = _acquire_lock(out)
    try:
        c = Collector(coins, out, a.minutes * 60,
                      book_sample=a.book_sample,
                      candle_poll=a.candle_poll,
                      verbose=not a.quiet,
                      ws_url=a.ws_url, rest_url=a.rest_url,
                      max_bytes=int(a.max_gb * 1024**3))
        return c.run()
    finally:
        _release_lock(lp)


def cmd_smoke(a):
    out = BASE / "raw_smoke"
    lp = _acquire_lock(out)
    try:
        c = Collector(["NVDA", "TSLA", "GOOGL"], out, a.minutes * 60,
                      book_sample=1.0, candle_poll=20.0, verbose=True,
                      ws_url=a.ws_url, rest_url=a.rest_url,
                      max_bytes=int(a.max_gb * 1024**3))
        return c.run()
    finally:
        _release_lock(lp)


def _load_kind(root, kind):
    parts = sorted((Path(root) / kind).rglob("*.parquet"))
    if not parts:
        return pd.DataFrame()
    return pd.concat([pd.read_parquet(p) for p in parts],
                     ignore_index=True)


def cmd_validate(a):
    """Compare WS trades vs REST candles per coin per minute."""
    root = Path(a.dir)
    trades = _load_kind(root, "trade")
    candles = _load_kind(root, "candle")
    rep = {"dir": str(root), "n_trade_rows": len(trades),
           "n_candle_rows": len(candles), "per_coin": {}}
    if len(trades) and len(candles):
        tr = trades.copy()
        tr["minute"] = (tr.ts_ms // 60_000).astype("int64")
        ca = candles.copy()
        ca["minute"] = (ca.t_open // 60_000).astype("int64")
        for coin in sorted(set(tr.coin) | set(ca.coin)):
            tg = tr[tr.coin == coin].groupby("minute").agg(
                n=("tid", "size"), vol=("sz", "sum"),
                pxmin=("px", "min"), pxmax=("px", "max"))
            cg = ca[ca.coin == coin].set_index("minute")
            j = tg.join(cg[["n", "v", "l", "h"]], how="inner",
                        rsuffix="_c")
            if len(j) == 0:
                rep["per_coin"][coin] = {"joined_minutes": 0}
                continue
            n_match = (j.n == j.n_c).mean()
            vol_ratio = (j.vol / j.v.replace(0, pd.NA)).median()
            inside = ((j.pxmin >= j.l - 1e-9) &
                      (j.pxmax <= j.h + 1e-9)).mean()
            rep["per_coin"][coin] = {
                "joined_minutes": int(len(j)),
                "trade_count_match_rate": round(float(n_match), 4),
                "vol_ratio_median": round(float(vol_ratio), 4),
                "px_inside_candle_range_rate": round(float(inside), 4),
            }
    out = root / "validation_report.json"
    out.write_text(json.dumps(rep, indent=2))
    print(json.dumps(rep, indent=2))
    return rep


def cmd_health(a):
    root = Path(a.dir)
    hp = root / "health.json"
    if hp.exists():
        print(hp.read_text())
    else:
        # aggregate manifest + per-kind row counts
        man = root / "manifest.jsonl"
        agg = {}
        if man.exists():
            for line in man.read_text().splitlines():
                r = json.loads(line)
                agg[r["kind"]] = agg.get(r["kind"], 0) + r["rows"]
        print(json.dumps({"rows_by_kind": agg,
                          "dir_bytes": Store(root).dir_size()},
                         indent=2))


def cmd_test(a):
    import unittest
    # tests live at collector/tests (sibling of hlcol package)
    tdir = Path(__file__).resolve().parents[1] / "tests"
    suite = unittest.TestLoader().discover(str(tdir))
    res = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if res.wasSuccessful() else 1


def cmd_qualify(a):
    """Per-coin qualification report for a run dir (all 26 expected)."""
    root = Path(a.dir)
    trades = _load_kind(root, "trade")
    books = _load_kind(root, "book")
    candles = _load_kind(root, "candle")
    gaps = _load_kind(root, "gap")
    health = _load_kind(root, "health")

    t0 = t1 = None
    for df in (trades, books, candles):
        if len(df):
            col = "ts_ms" if "ts_ms" in df else "t_open"
            t0 = df[col].min() if t0 is None else min(t0, df[col].min())
            t1 = df[col].max() if t1 is None else max(t1, df[col].max())
    window_min = ((t1 - t0) / 60_000) if (t0 and t1) else 0

    gap_ms = 0
    if len(gaps):
        gap_ms = int((gaps.to_ms.fillna(gaps.from_ms)
                      - gaps.from_ms).sum())

    per_coin = {}
    for coin in config.COINS:
        full = f"xyz:{coin}"
        tr = trades[trades.coin == full] if len(trades) else trades
        bk = books[books.coin == full] if len(books) else books
        ca = candles[candles.coin == full] if len(candles) else candles
        n_tr = len(tr)
        n_bk = len(bk)
        closed = int(ca.closed.sum()) if len(ca) and "closed" in ca else 0
        cov = closed / window_min if window_min else 0.0
        # expected closed 1m bars in observed window
        per_coin[coin] = {
            "trades": int(n_tr),
            "books": int(n_bk),
            "candles_closed": closed,
            "candle_coverage": round(min(cov, 1.0), 4),
            "has_trades": n_tr > 0, "has_books": n_bk > 0,
            "has_candles": closed > 0,
        }

    stale_events = 0
    if len(health) and "stale_coins" in health:
        stale_events = int(sum(len(x) for x in health.stale_coins))

    rep = {
        "dir": str(root), "window_min": round(window_min, 1),
        "coins_expected": len(config.COINS),
        "totals": {"trades": len(trades), "books": len(books),
                   "candles": len(candles), "gaps": len(gaps),
                   "gap_ms_total": gap_ms, "stale_events": stale_events},
        "per_coin": per_coin,
        "store": Store(root).health_summary(),
    }
    missing = [c for c, r in per_coin.items()
               if not (r["has_trades"] and r["has_books"]
                       and r["has_candles"])]
    rep["coins_with_any_missing_stream"] = missing
    out = root / "qualification_report.json"
    out.write_text(json.dumps(rep, indent=2))
    print(json.dumps({k: rep[k] for k in
                      ("window_min", "totals",
                       "coins_with_any_missing_stream")}, indent=2))
    return rep


def main():
    p = argparse.ArgumentParser(prog="hlcol")
    sub = p.add_subparsers(dest="cmd", required=True)

    def _feed_args(p):
        p.add_argument("--ws-url", default=config.WS_URL)
        p.add_argument("--rest-url", default=config.REST_URL)
        p.add_argument("--max-gb", type=float,
                       default=config.MAX_STORE_BYTES / 1024**3)

    c = sub.add_parser("collect")
    c.add_argument("--coins", default=None)
    c.add_argument("--minutes", type=float, default=5)
    c.add_argument("--out", default=None)
    c.add_argument("--book-sample", type=float,
                   default=config.BOOK_SAMPLE_SEC)
    c.add_argument("--candle-poll", type=float,
                   default=config.CANDLE_POLL_SEC)
    c.add_argument("--quiet", action="store_true")
    _feed_args(c)
    c.set_defaults(fn=cmd_collect)

    s = sub.add_parser("smoke")
    s.add_argument("--minutes", type=float, default=5)
    _feed_args(s)
    s.set_defaults(fn=cmd_smoke)

    q = sub.add_parser("qualify")
    q.add_argument("--dir", required=True)
    q.set_defaults(fn=cmd_qualify)

    v = sub.add_parser("validate")
    v.add_argument("--dir", required=True)
    v.set_defaults(fn=cmd_validate)

    h = sub.add_parser("health")
    h.add_argument("--dir", required=True)
    h.set_defaults(fn=cmd_health)

    t = sub.add_parser("test")
    t.set_defaults(fn=cmd_test)

    a = p.parse_args()
    rc = a.fn(a)
    sys.exit(rc if isinstance(rc, int) else 0)


if __name__ == "__main__":
    main()
