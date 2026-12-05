"""Normalization, pseudonymization, dedup keys, integrity checks.

Semantics verified vs official endpoints during bounded smoke test;
anything not empirically confirmed is flagged `unverified` in records
and the validation memo — never assumed equivalent to reservoir.
"""
import hashlib
import time

from . import config


def pseudo(addr: str) -> str:
    """Stable within-study pseudonym; salt stays local."""
    return "0x" + hashlib.sha256(
        (config.PSEUDO_SALT + addr.lower()).encode()).hexdigest()[:16]


def norm_trade(t: dict, now_ms: int) -> dict:
    """One WS trade -> normalized record. users[] order treated as
    (buyer, seller) INFERRED from side-consistency only -> flagged."""
    users = t.get("users") or []
    ua = pseudo(users[0]) if len(users) > 0 else None
    ub = pseudo(users[1]) if len(users) > 1 else None
    px, sz = float(t["px"]), float(t["sz"])
    return {
        "kind": "trade", "coin": t["coin"], "ts_ms": int(t["time"]),
        "tid": str(t["tid"]), "side": t.get("side"),
        "px": px, "sz": sz, "notional": px * sz,
        "ua": ua, "ub": ub, "n_users": len(users),
        "tx": t.get("hash"),
        "side_semantics": "unverified_AB_ba",
        "ts_ok": abs(int(t["time"]) - now_ms) < 30 * 60_000,
    }


def norm_book(msg_time_ms: int, coin: str, levels: list,
              top: int = config.TOP_LEVELS) -> dict:
    """l2Book snapshot -> top-N normalized record."""
    bids = [[float(l["px"]), float(l["sz"]), int(l.get("n", 0))]
            for l in (levels[0] if levels else [])[:top]]
    asks = [[float(l["px"]), float(l["sz"]), int(l.get("n", 0))]
            for l in (levels[1] if len(levels) > 1 else [])[:top]]
    bb = bids[0][0] if bids else None
    ba = asks[0][0] if asks else None
    return {
        "kind": "book", "coin": coin, "ts_ms": int(msg_time_ms),
        "bids": bids, "asks": asks,
        "best_bid": bb, "best_ask": ba,
        "spread": (ba - bb) if (bb and ba) else None,
        "mid": (bb + ba) / 2 if (bb and ba) else None,
        "n_bid_levels": len(bids), "n_ask_levels": len(asks),
    }


def norm_candle(row: dict, coin: str, now_ms: int) -> dict:
    """REST candleSnapshot row -> record. Only CLOSED bars kept:
    bar covers [t, T] with T the last ms INCLUSIVE (span 59999);
    closed iff T < now."""
    t_open, t_close = int(row["t"]), int(row["T"])
    return {
        "kind": "candle", "coin": coin, "t_open": t_open,
        "t_close": t_close, "o": float(row["o"]), "h": float(row["h"]),
        "l": float(row["l"]), "c": float(row["c"]),
        "v": float(row["v"]), "n": int(row["n"]),
        "closed": t_close <= now_ms,
    }


def dedup_key(rec: dict) -> str:
    k = rec["kind"]
    if k == "trade":
        return f"trade:{rec['coin']}:{rec['tid']}"
    if k == "book":
        return f"book:{rec['coin']}:{rec['ts_ms']}"
    if k == "candle":
        return f"candle:{rec['coin']}:{rec['t_open']}"
    if k == "gap":
        return f"gap:{rec.get('id','')}"
    return f"{k}:{rec.get('coin','')}:{rec.get('ts_ms', rec.get('t_open',''))}"


def integrity_check(rec: dict, conn_since_ms: int) -> list:
    """Return list of violation tags (empty = clean)."""
    v = []
    if rec["kind"] == "trade":
        if not rec["ts_ok"]:
            v.append("ts_out_of_window")
        if rec["n_users"] != 2:
            v.append("users_incomplete")
        if rec["px"] <= 0 or rec["sz"] <= 0:
            v.append("nonpositive_px_sz")
    elif rec["kind"] == "book":
        if rec["best_bid"] is None or rec["best_ask"] is None:
            v.append("empty_book_side")
        elif rec["best_ask"] <= rec["best_bid"]:
            v.append("crossed_book")
    elif rec["kind"] == "candle":
        if rec["closed"] is False:
            v.append("candle_not_closed")
        # HL candleSnapshot T is the LAST ms INCLUSIVE: span = 59999
        if not (59_999 <= rec["t_close"] - rec["t_open"] <= 60_000):
            v.append("candle_span_not_1m")
    return v


def now_ms() -> int:
    return int(time.time() * 1000)
