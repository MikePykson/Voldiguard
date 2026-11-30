"""Integration: closed market candles -> real strategies -> real paper account.

We simulate only the exchange. The main_scripts/main*.py while loops are NOT
called here; they should eventually expose a testable signal-dispatch helper.
"""

import pytest

from voldiguard.trading import money
from voldiguard.data import market_data, csv_io, ohlcv_validator as data_validation
from voldiguard.strategies import bounce_back, breakout_signal


def test_breakout_signal_opens_position_with_correct_levels(
    exchange_stub, breakout_rows, account
):
    exchange_stub.rows = breakout_rows
    closed = market_data.closed_candles("BTC/USD", "1m", 2)
    signal = breakout_signal(closed)

    assert signal is not None
    trade_id = account.buy_cash(1_000, **signal, price=closed[-1][4])

    assert trade_id in account.positions
    trade = account.positions[trade_id]
    assert trade["type"] == "buy"
    assert trade["entry_price"] == pytest.approx(114)
    assert trade["stop_loss"] == pytest.approx(90)
    assert trade["take_profit"] == pytest.approx(162)
    assert trade["stop_loss"] < trade["entry_price"] < trade["take_profit"]
    # Includes entry fee, with a small tolerance for quantity rounding.
    assert 999.99 <= (20_000 - account.cash) <= 1_000.01


def test_bounce_back_signal_opens_position_with_correct_levels(
    exchange_stub, bounce_rows, account
):
    exchange_stub.rows = bounce_rows
    closed = market_data.closed_candles("BTC/USD", "1m", 2)
    signal = bounce_back(closed)

    assert signal is not None
    trade_id = account.buy_cash(1_000, **signal, price=closed[-1][4])

    assert trade_id in account.positions
    trade = account.positions[trade_id]
    assert trade["entry_price"] == pytest.approx(108)
    assert trade["stop_loss"] == pytest.approx(94.08)
    assert trade["take_profit"] == pytest.approx(115.656)
    assert trade["stop_loss"] < trade["entry_price"] < trade["take_profit"]


def test_changing_unfinished_candle_cannot_change_closed_signal(
    exchange_stub, breakout_rows, make_candle
):
    exchange_stub.rows = breakout_rows
    first_closed = market_data.closed_candles("BTC/USD", "1m", 2)
    first_signal = breakout_signal(first_closed)

    # Deliberately mutate ONLY the incomplete candle's price.
    exchange_stub.rows[-1] = make_candle(2, 114, 1_000_010, 100, 1_000_000)
    second_closed = market_data.closed_candles("BTC/USD", "1m", 2)

    assert first_closed == second_closed
    assert breakout_signal(second_closed) == first_signal


def test_no_signal_creates_no_position(exchange_stub, make_candle, account):
    exchange_stub.rows = [
        make_candle(0, 100, 110, 90, 105),
        make_candle(1, 105, 108, 101, 104),  # no breakout or lower-wick signal
        make_candle(2),
    ]
    closed = market_data.closed_candles("BTC/USD", "1m", 2)
    signals = (breakout_signal(closed), bounce_back(closed))

    assert signals == (None, None)
    for signal in signals:
        if signal is not None:
            account.buy_cash(1_000, **signal, price=closed[-1][4])
    assert account.positions == {}
    assert account.cash == 20_000


def test_bad_candle_removed_before_strategy_cannot_trigger_trade(
    exchange_stub, make_candle, output_dirs, account
):
    exchange_stub.rows = [
        make_candle(0),
        make_candle(1, 105, 108, 102, 114),  # malformed high/close
        make_candle(2),
    ]
    path = csv_io.file_convert(
        market_data.closed_candles("BTC/USD", "1m", 2), "strategy_input.csv"
    )
    cleaned = data_validation.Config(path).clean()
    # Extract cleaned OHLCV fields; a single valid row is not enough to break out.
    candles = cleaned[["timestamp", "open", "high", "low", "close", "volume"]].to_numpy()
    signal = breakout_signal(candles)

    assert len(candles) == 1
    assert signal is None
    assert account.positions == {}


def test_strategy_trade_value_matches_money_module(exchange_stub, breakout_rows, account):
    exchange_stub.rows = breakout_rows
    closed = market_data.closed_candles("BTC/USD", "1m", 2)
    signal = breakout_signal(closed)
    trade_id = account.buy_cash(900, **signal, price=closed[-1][4])
    trade = account.positions[trade_id]

    expected_value = money.position_value(trade["entry_price"], trade["amount"])
    assert trade["fee"]["cost"] == pytest.approx(expected_value * 0.002)
    assert 20_000 - account.cash == pytest.approx(expected_value + trade["fee"]["cost"])
