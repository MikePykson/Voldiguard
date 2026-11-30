"""Integration: synchronous CCXT facade -> OHLCV conversion -> CSV validator.

These are integration tests, not a live exchange test. The real market_data
and data_validation functions run, with only Kraken replaced by FakeExchange.
"""

import pandas as pd
import pytest

from voldiguard.data import market_data, csv_io, ohlcv_validator as data_validation


def test_closed_candles_excludes_the_unfinished_candle(exchange_stub, breakout_rows):
    exchange_stub.rows = breakout_rows

    rows = market_data.closed_candles("BTC/USD", "1m", 2)

    assert rows == breakout_rows[:2]
    # To return 2 CLOSED candles, the fetch must request 3 total candles.
    assert exchange_stub.ohlcv_calls == [("BTC/USD", "1m", 3, None)]


def test_fetched_candles_roundtrip_through_csv_and_cleaning(
    exchange_stub, breakout_rows, output_dirs
):
    exchange_stub.rows = breakout_rows
    raw_dir, clean_dir = output_dirs

    rows = market_data.closed_candles("BTC/USD", "1m", 2)
    csv_path = csv_io.file_convert(rows, "pipeline.csv")
    validator = data_validation.Config(csv_path)
    cleaned = validator.clean()

    assert csv_path == raw_dir / "pipeline.csv"
    assert validator.errors == []
    assert len(cleaned) == 2
    assert cleaned["close"].tolist() == [105, 114]
    assert cleaned["timestamp"].is_monotonic_increasing
    assert (clean_dir / "clean_pipeline.csv").exists()
    # The CSV writer's UTC string format must remain compatible with Config.
    assert pd.read_csv(csv_path)["timestamp"].iloc[0] == "2024-01-01T00:00:00Z"


def test_cleaning_rejects_malformed_exchange_candle_without_losing_good_row(
    exchange_stub, make_candle, output_dirs
):
    exchange_stub.rows = [
        make_candle(0, 100, 110, 90, 105),
        make_candle(1, 105, 108, 102, 114),  # HIGH < CLOSE: malformed
        make_candle(2, 114, 120, 109, 116),  # unfinished
    ]
    _, clean_dir = output_dirs

    path = csv_io.file_convert(
        market_data.closed_candles("BTC/USD", "1m", 2), "bad_row.csv"
    )
    validator = data_validation.Config(path)
    cleaned = validator.clean()

    assert len(validator.errors) >= 1
    assert {e["index"] for e in validator.errors} == {1}
    assert len(cleaned) == 1
    assert cleaned.iloc[0]["close"] == pytest.approx(105)
    assert (clean_dir / "errors_bad_row.csv.txt").exists()


def test_duplicate_closed_timestamp_is_removed_by_cleaner(
    exchange_stub, make_candle, output_dirs
):
    first = make_candle(0)
    second = make_candle(1, 105, 114, 100, 110)
    duplicate = make_candle(1, 105, 115, 100, 111)
    exchange_stub.rows = [first, second, duplicate, make_candle(3)]

    csv_path = csv_io.file_convert(
        market_data.closed_candles("BTC/USD", "1m", 3), "duplicates.csv"
    )
    validator = data_validation.Config(csv_path)
    cleaned = validator.clean()

    assert len(cleaned) == 2
    assert cleaned["timestamp"].is_unique
    assert any("Duplicate" in e["error"] for e in validator.errors)
