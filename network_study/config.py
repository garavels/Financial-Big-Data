"""Shared configuration for the trader-network proof of concept."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "clean" / "hyperliquid"
FIG = ROOT / "figures" / "network_study"
RAW = ROOT / "data" / "raw" / "hyperliquid"

HF_BASE = "https://huggingface.co/datasets/Hydromancer/hyperliquid-reservoir/resolve/main"

COINS = [
    # original three
    "xyz:NVDA", "xyz:TSLA", "xyz:GOOGL",
    # tier 1: consistent US mega/large-cap tech
    "xyz:INTC", "xyz:AMD", "xyz:MU", "xyz:AAPL", "xyz:MSFT", "xyz:AMZN",
    "xyz:META", "xyz:HOOD",
    # tier 2: attention-cycle names
    "xyz:SNDK", "xyz:SKHX", "xyz:CRCL", "xyz:SPCX", "xyz:NBIS", "xyz:CRWV",
]
COIN_TAG = {c: c.split(":", 1)[1] for c in COINS}

# ~4 months analysis (2026-07-20..2026-11-17) + 2 warmup days
ANALYSIS_START = "2026-07-20"
ANALYSIS_END = "2026-11-17"          # inclusive
WARMUP_DAYS = 2

FILL_COLS = [
    "coin", "side", "price", "size", "timestamp", "address",
    "crossed", "trade_id", "is_liquidation", "direction", "start_position",
]
BOOK_COLS = ["coin", "dex", "time", "bids", "asks"]
CANDLE_COLS = ["minute", "coin", "open", "high", "low", "close", "volume"]

BIN_MIN = 5          # feature aggregation interval
NET_WINDOW_MIN = 60  # trailing network construction window
RIDGE_ALPHA = 10.0
N_BOOT = 500
BOOT_BLOCK = 288     # ~1 day of 5-min bins
SEED = 7
