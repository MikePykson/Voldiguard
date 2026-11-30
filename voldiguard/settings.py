"""Project-wide constants and folder paths."""
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
RAW_DATA = DATA_DIR / "raw"
CLEAN_DATA = DATA_DIR / "clean"

TIME_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
PRICE_COLS = ["open", "high", "low", "close"]
SCHEMA = [
    "timestamp",
    "open",
    "high",
    "low",
    "close",
    "volume",
]
