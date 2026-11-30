"""Shared integration fixtures; no live Kraken requests or real orders.

Place this directory under Voldiguard/tests/integration/ and run pytest
from the project root. Unlike unit tests, these use the real market_data,
data_validation, strategies, money, paper_account and stop_monitor functions.
Only the external CCXT exchange is replaced.
"""

from copy import deepcopy
from unittest.mock import patch

import ccxt
import pytest

# Voldiguard currently loads Kraken markets when voldiguard.exchange is imported.
# Prevent that *initial* network request while collecting integration tests.
# The fixture below replaces both Voldiguard's broker references for each test.
with patch.object(ccxt.kraken, "load_markets", return_value={}):
    from voldiguard.trading import account as paper_account
    from voldiguard.data import market_data, csv_io, ohlcv_validator as data_validation


class FakeExchange:
    """Minimal deterministic substitute for the synchronous Kraken client.

    Only implements the CCXT surface used by the real Voldiguard voldiguard.
    Deliberately not an attempt to emulate all exchange precision/fill rules.
    """

    symbols = ["BTC/USD"]
    timeframes = {"1m": "1m", "5m": "5m"}

    def __init__(self):
        self.rows = []
        self.ohlcv_calls = []
        self.ticker_calls = []
        self.ohlcv_error = None
        self.ticker_error = None
        self.last_price = 100.0
        self.details = {
            "percentage": True,
            "maker": 0.001,
            "taker": 0.002,
            "limits": {"amount": {"min": 0.0001}, "cost": {"min": 10}},
            "quote": "USD",
        }

    def load_markets(self):
        return {}

    def market(self, symbol):
        assert symbol in self.symbols
        return self.details

    def amount_to_precision(self, symbol, amount):
        assert symbol in self.symbols
        return str(round(float(amount), 8))

    def price_to_precision(self, symbol, price):
        assert symbol in self.symbols
        return str(round(float(price), 2))

    def fetch_ohlcv(self, symbol, timeframe, limit=None, since=None):
        self.ohlcv_calls.append((symbol, timeframe, limit, since))
        if self.ohlcv_error is not None:
            raise self.ohlcv_error
        # Pretend that the requested number of candles is returned, oldest first.
        # Copy data so a test cannot accidentally modify subsequent responses.
        return deepcopy(self.rows[:limit])

    def fetch_ticker(self, symbol):
        self.ticker_calls.append(symbol)
        if self.ticker_error is not None:
            raise self.ticker_error
        return {"last": self.last_price}


@pytest.fixture
def exchange_stub(monkeypatch):
    """One shared fake, injected at *both* market and account boundaries."""
    broker = FakeExchange()
    monkeypatch.setattr(market_data, "exchange", broker)
    monkeypatch.setattr(market_data, "VALID_SYMBOLS", list(broker.symbols))
    monkeypatch.setattr(market_data, "VALID_TIMEFRAMES", list(broker.timeframes))
    monkeypatch.setattr(paper_account, "broker", broker)
    return broker


@pytest.fixture
def account(exchange_stub):
    """A fresh real paper account for each g test."""
    return paper_account.Account(20_000, "BTC/USD")


@pytest.fixture
def output_dirs(monkeypatch, tmp_path):
    """Never write cleaned/raw CSV output into the user's project data folder."""
    raw = tmp_path / "raw"
    clean = tmp_path / "clean"
    raw.mkdir()
    clean.mkdir()
    monkeypatch.setattr(csv_io, "RAW_DATA", raw)
    monkeypatch.setattr(csv_io, "filename", False)
    monkeypatch.setattr(data_validation, "CLEAN_DATA", clean)
    return raw, clean


@pytest.fixture
def make_candle():
    """CCXT OHLCV row: [UTC milliseconds, open, high, low, close, volume]."""
    def create(index, open_=100, high=110, low=90, close=105, volume=5):
        timestamp = 1_704_067_200_000 + index * 60_000  # 2024-01-01, 1m candles
        return [timestamp, open_, high, low, close, volume]
    return create


@pytest.fixture
def breakout_rows(make_candle):
    """Two closed candles producing a long breakout, plus an unfinished candle."""
    return [
        make_candle(0, 100, 110, 90, 105),
        make_candle(1, 105, 118, 102, 114),
        make_candle(2, 114, 120, 110, 116),  # still-forming, must be excluded
    ]


@pytest.fixture
def bounce_rows(make_candle):
    """Two closed candles whose second has a strong lower wick, plus live candle."""
    return [
        make_candle(0, 100, 110, 90, 105),
        make_candle(1, 107, 110, 96, 108),
        make_candle(2, 108, 115, 103, 109),
    ]
