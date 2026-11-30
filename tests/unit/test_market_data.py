"""Unit tests for Voldiguard's voldiguard.market_data.

Run from the repository root:
    python -m pytest tests/unit/test_market_data.py -v -ra

Kraken is replaced with a predictable local fake; no network or real trading.
The tests at the bottom are deliberately stricter contract tests: they may fail
until you improve market_data.py. See the accompanying Markdown notes.
"""

from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

import ccxt
import pandas as pd
import pytest

# exchange.py currently invokes load_markets() when imported. Prevent a network
# request during collection, as in test_paper_account.py.
with patch.object(ccxt.kraken, "load_markets", return_value={}):
    from voldiguard.data import market_data, csv_io
    from voldiguard.app import cli

# Two realistic OHLCV candles: [timestamp_ms, open, high, low, close, volume].
# 2024-01-01 00:00 and 00:01 UTC.
CANDLE_A = [1704067200000, 100.0, 110.0, 90.0, 105.0, 12.5]
CANDLE_B = [1704067260000, 105.0, 112.0, 101.0, 108.0, 8.0]
CANDLE_C = [1704067320000, 108.0, 115.0, 107.0, 110.0, 9.0]


class FakeExchange:
    """Supply OHLCV rows and record exactly what market_data sends to CCXT."""

    def __init__(self):
        self.rows = []
        self.calls = []
        self.error = None

    def fetch_ohlcv(self, symbol, timeframe, limit=None, since=None):
        self.calls.append((symbol, timeframe, limit, since))
        if self.error is not None:
            raise self.error
        return self.rows


@pytest.fixture
def fake_exchange(monkeypatch):
    """Fresh fake and supported-market lists for each test."""
    exchange = FakeExchange()
    monkeypatch.setattr(market_data, "exchange", exchange)
    # These are captured at import time in the current market_data.py.
    monkeypatch.setattr(market_data, "VALID_SYMBOLS", ["BTC/USD", "ETH/USD"])
    monkeypatch.setattr(market_data, "VALID_TIMEFRAMES", ["1m", "5m", "1h"])
    monkeypatch.setattr(cli, "VALID_SYMBOLS", ["BTC/USD", "ETH/USD"])
    monkeypatch.setattr(cli, "VALID_TIMEFRAMES", ["1m", "5m", "1h"])
    return exchange


@pytest.fixture
def raw_folder(monkeypatch, tmp_path):
    """Redirect CSV writes to pytest's temporary directory, never real data/."""
    folder = tmp_path / "raw"
    monkeypatch.setattr(csv_io, "RAW_DATA", folder)
    monkeypatch.setattr(csv_io, "filename", False)
    return folder


# ---------------------------------------------------------------------------
# 1. ohlcv_data() — argument validation and exchange calls
# ---------------------------------------------------------------------------


def test_ohlcv_data_forwards_arguments_and_returns_exchange_rows(fake_exchange):
    fake_exchange.rows = [CANDLE_A, CANDLE_B]

    result = market_data.ohlcv_data("BTC/USD", "1m", 2, since=1704067200000)

    assert result == [CANDLE_A, CANDLE_B]
    assert fake_exchange.calls == [("BTC/USD", "1m", 2, 1704067200000)]


@pytest.mark.parametrize("symbol,timeframe", [
    ("BTC/USD", "1m"),
    ("BTC/USD", "1h"),
    ("ETH/USD", "5m"),
])
def test_ohlcv_data_accepts_supported_markets(fake_exchange, symbol, timeframe):
    market_data.ohlcv_data(symbol, timeframe, 3)
    assert fake_exchange.calls == [(symbol, timeframe, 3, None)]


@pytest.mark.parametrize("symbol", ["XRP/USD", "", None, 123, True])
def test_ohlcv_data_rejects_unsupported_symbol(fake_exchange, symbol):
    with pytest.raises(market_data.MarketError, match="Invalid symbol"):
        market_data.ohlcv_data(symbol, "1m", 2)
    assert fake_exchange.calls == []


@pytest.mark.parametrize("timeframe", ["2m", "", None, 1, True])
def test_ohlcv_data_rejects_unsupported_timeframe(fake_exchange, timeframe):
    with pytest.raises(market_data.MarketError, match="Invalid timeframe"):
        market_data.ohlcv_data("BTC/USD", timeframe, 2)
    assert fake_exchange.calls == []


@pytest.mark.parametrize("limit", ["not-a-number", None, True, 0, -5,
                                   float("nan"), float("inf")])
def test_ohlcv_data_rejects_invalid_limit_before_fetch(fake_exchange, limit):
    with pytest.raises(market_data.MarketError):
        market_data.ohlcv_data("BTC/USD", "1m", limit)
    assert fake_exchange.calls == []


def test_ohlcv_data_does_not_change_empty_exchange_response(fake_exchange):
    assert market_data.ohlcv_data("BTC/USD", "1m", 3) == []
    assert len(fake_exchange.calls) == 1


def test_ohlcv_data_propagates_exchange_failure(fake_exchange):
    fake_exchange.error = ConnectionError("simulated exchange outage")
    with pytest.raises(ConnectionError, match="simulated exchange outage"):
        market_data.ohlcv_data("BTC/USD", "1m", 3)
    assert len(fake_exchange.calls) == 1


# ---------------------------------------------------------------------------
# 2. closed_candles() — fetch one extra candle; discard newest
# ---------------------------------------------------------------------------


def test_closed_candles_drops_last_and_fetches_one_extra(fake_exchange):
    fake_exchange.rows = [CANDLE_A, CANDLE_B, CANDLE_C]

    result = market_data.closed_candles("BTC/USD", "1m", 2)

    assert result == [CANDLE_A, CANDLE_B]
    assert fake_exchange.calls == [("BTC/USD", "1m", 3, None)]


@pytest.mark.parametrize("rows", [[], [CANDLE_A]])
def test_closed_candles_has_no_complete_rows_with_zero_or_one_response(fake_exchange, rows):
    fake_exchange.rows = rows
    assert market_data.closed_candles("BTC/USD", "1m", 2) == []


def test_closed_candles_does_not_mutate_exchange_rows(fake_exchange):
    fake_exchange.rows = [CANDLE_A.copy(), CANDLE_B.copy(), CANDLE_C.copy()]
    before = deepcopy(fake_exchange.rows)

    market_data.closed_candles("BTC/USD", "1m", 2)

    assert fake_exchange.rows == before


# ---------------------------------------------------------------------------
# 3. file_convert() — CSV format, filename safety, and data integrity
# ---------------------------------------------------------------------------


def test_file_convert_writes_correct_schema_and_values(raw_folder):
    path = csv_io.file_convert([CANDLE_A, CANDLE_B], "history.csv")

    assert path == raw_folder / "history.csv"
    assert path.is_file()
    df = pd.read_csv(path)
    assert list(df.columns) == ["timestamp", "open", "high", "low", "close", "volume"]
    assert df["timestamp"].tolist() == ["2024-01-01T00:00:00Z", "2024-01-01T00:01:00Z"]
    assert df["open"].tolist() == pytest.approx([100, 105])
    assert df["high"].tolist() == pytest.approx([110, 112])
    assert df["low"].tolist() == pytest.approx([90, 101])
    assert df["close"].tolist() == pytest.approx([105, 108])
    assert df["volume"].tolist() == pytest.approx([12.5, 8])


def test_file_convert_creates_missing_raw_directory(raw_folder):
    assert not raw_folder.exists()
    result = csv_io.file_convert([CANDLE_A], "candles.csv")
    assert raw_folder.is_dir()
    assert result.is_file()


def test_file_convert_uses_default_filename(raw_folder):
    result = csv_io.file_convert([CANDLE_A])
    assert result == raw_folder / "ohlcv.csv"


@pytest.mark.parametrize("requested", ["../outside.csv", "subfolder/example.csv", "/tmp/example.csv"])
def test_file_convert_strips_directories_from_given_filename(raw_folder, requested):
    result = csv_io.file_convert([CANDLE_A], requested)
    assert result.parent == raw_folder
    assert result.name == Path(requested).name
    assert result.exists()


def test_file_convert_writes_headers_for_empty_data(raw_folder):
    result = csv_io.file_convert([], "empty.csv")
    df = pd.read_csv(result)
    assert df.empty
    assert list(df.columns) == ["timestamp", "open", "high", "low", "close", "volume"]


def test_file_convert_does_not_modify_input_candles(raw_folder):
    rows = [CANDLE_A.copy(), CANDLE_B.copy()]
    before = deepcopy(rows)
    csv_io.file_convert(rows, "unchanged.csv")
    assert rows == before


@pytest.mark.parametrize("broken_row", [[], [1704067200000, 100], [1704067200000] * 5])
def test_file_convert_rejects_incomplete_candle_without_writing_file(raw_folder, broken_row):
    with pytest.raises(IndexError):
        csv_io.file_convert([broken_row], "broken.csv")
    assert not (raw_folder / "broken.csv").exists()


def test_file_convert_rejects_invalid_timestamp_without_writing_file(raw_folder):
    invalid = ["invalid-time", 100, 110, 90, 105, 12.5]
    with pytest.raises((ValueError, TypeError)):
        csv_io.file_convert([invalid], "bad_timestamp.csv")
    assert not (raw_folder / "bad_timestamp.csv").exists()


def test_file_convert_interactive_filename_mode(monkeypatch, raw_folder):
    monkeypatch.setattr(csv_io, "filename", True)
    monkeypatch.setattr("builtins.input", lambda prompt: "from_prompt.csv")

    result = csv_io.file_convert([CANDLE_A])

    assert result == raw_folder / "from_prompt.csv"
    assert result.exists()


# ---------------------------------------------------------------------------
# 4. repeat_ohlcv_data() — interactive input without a real terminal
# ---------------------------------------------------------------------------


def test_repeat_ohlcv_data_retries_bad_inputs(monkeypatch, fake_exchange):
    # Invalid symbol, valid symbol; invalid timeframe, valid timeframe;
    # non-numeric limit, zero limit, valid limit.
    inputs = iter(["BAD/USD", "BTC/USD", "2m", "1m", "oops", "0", "2"])
    monkeypatch.setattr("builtins.input", lambda prompt: next(inputs))
    captured = []

    def fake_ohlcv_data(symbol, timeframe, limit):
        captured.append((symbol, timeframe, limit))
        return [CANDLE_A]

    monkeypatch.setattr(cli, "ohlcv_data", fake_ohlcv_data)

    assert cli.repeat_ohlcv_data() == [CANDLE_A]
    assert captured == [("BTC/USD", "1m", 2)]


# ---------------------------------------------------------------------------
# 5. BUG-FINDING TESTS — intended contracts; may fail on current source.
# These should NOT be weakened merely to make the suite pass.
# ---------------------------------------------------------------------------


def test_ohlcv_data_converts_numeric_string_limit_before_fetch(fake_exchange):
    """A validated string limit should reach CCXT as an integer, not a string."""
    market_data.ohlcv_data("BTC/USD", "1m", "2")
    assert fake_exchange.calls == [("BTC/USD", "1m", 2, None)]


@pytest.mark.parametrize("limit", [0.5, 2.5])
def test_ohlcv_data_rejects_fractional_candle_counts(fake_exchange, limit):
    """CCXT limit is a candle COUNT, so a noninteger must be rejected."""
    with pytest.raises(market_data.MarketError):
        market_data.ohlcv_data("BTC/USD", "1m", limit)
    assert fake_exchange.calls == []


@pytest.mark.parametrize("limit", [0, "bad", None])
def test_closed_candles_checks_limit_before_arithmetic(fake_exchange, limit):
    """Invalid counts should raise MarketError, not TypeError or fetch candles."""
    with pytest.raises(market_data.MarketError):
        market_data.closed_candles("BTC/USD", "1m", limit)
    assert fake_exchange.calls == []
