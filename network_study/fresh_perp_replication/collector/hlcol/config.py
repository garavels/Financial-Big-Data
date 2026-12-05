"""Frozen collector configuration. Union of orig-17 primary +
provisional top-25 cohort, deduped by instrument (xyz:NAME)."""

ORIG17 = ["NVDA", "TSLA", "GOOGL", "INTC", "AMD", "MU", "AAPL", "MSFT",
          "AMZN", "META", "HOOD", "SNDK", "SKHX", "CRCL", "SPCX",
          "NBIS", "CRWV"]
TOP25_NEW = ["SMSN", "MSTR", "MRVL", "MRNA", "CBRS", "KIOXIA",
             "COIN", "LITE", "RKLB"]
COINS = sorted(set(ORIG17) | set(TOP25_NEW))  # 26 instruments

WS_URL = "wss://api.hyperliquid.xyz/ws"
REST_URL = "https://api.hyperliquid.xyz/info"

# bounded-resource defaults (override via CLI)
BOOK_SAMPLE_SEC = 1.0        # first l2Book update per coin per window
CANDLE_POLL_SEC = 60.0       # REST candleSnapshot poll cadence
CANDLE_LOOKBACK = 10         # bars requested per poll
PING_SEC = 30.0
RECONNECT_BACKOFF = (1, 2, 5, 15, 30)
MAX_RECONNECT_GAP_SEC = 300  # flag gaps longer than this explicitly
HEALTHY_CONN_SEC = 60.0      # uptime above this -> fixed 5s redial delay
RECONNECT_DELAY_SEC = 5.0    # delay before redial after a healthy conn
SUBSCRIBE_DELAY_SEC = 0.1    # stagger subs; burst kills the conn
LOCK_NAME = "collector.lock"

# disk / batch limits
MAX_STORE_BYTES = 2 * 1024**3      # 2 GiB per run dir
FLUSH_ROWS = 20_000                # rows per parquet part
FLUSH_SEC = 30.0

# stale vs gap separation
WS_STALE_SEC = 120.0        # no WS msg at all -> suspect
BOOK_STALE_SEC = 30.0       # no book update -> book stale flag

# pseudonym salt: stable within study; never published
PSEUDO_SALT = "fresh-perp-replication-v1"
TOP_LEVELS = 20             # match reservoir top-20 book depth
