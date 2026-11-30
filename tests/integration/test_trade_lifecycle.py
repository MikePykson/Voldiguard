"""Integration: real strategy + paper account + stop monitor + money ledger."""

import pytest

from voldiguard.trading import stop_monitor, money
from voldiguard.data import market_data
from voldiguard.strategies import breakout_signal


@pytest.mark.parametrize("trigger", ["stop_loss", "take_profit"])
def test_breakout_trade_lifecycle_reconciles_fees_and_cash(
    exchange_stub, breakout_rows, account, trigger
):
    exchange_stub.rows = breakout_rows
    closed = market_data.closed_candles("BTC/USD", "1m", 2)
    signal = breakout_signal(closed)
    starting_cash = account.cash
    trade_id = account.buy_cash(1_000, **signal, price=closed[-1][4])

    assert trade_id in account.positions
    opened = account.positions[trade_id].copy()
    assert account.trade_history == {}
    stop_monitor.check_positions(account, signal[trigger])

    assert trade_id not in account.positions
    assert trade_id in account.trade_history
    completed = account.trade_history[trade_id]
    assert completed["exit_price"] == pytest.approx(signal[trigger])
    # Independent numerical oracle: don't use net_profit() to verify itself.
    amount = opened["amount"]
    entry_price = opened["entry_price"]
    exit_price = signal[trigger]
    expected_entry_fee = entry_price * amount * 0.002
    expected_exit_fee = exit_price * amount * 0.002
    expected_gross = (exit_price - entry_price) * amount
    expected_net = expected_gross - expected_entry_fee - expected_exit_fee
    assert completed["fee"]["cost"] == pytest.approx(expected_entry_fee)
    assert completed["exit_fee"]["cost"] == pytest.approx(expected_exit_fee)
    assert completed["gross_profit"] == pytest.approx(expected_gross)
    assert completed["net_profit"] == pytest.approx(expected_net)
    assert account.cash == pytest.approx(starting_cash + expected_net)
    assert (expected_net < 0) == (trigger == "stop_loss")


def test_monitor_only_exits_positions_whose_protection_is_triggered(account):
    keep_id = account._open_position(1, "buy", stop_loss=90, take_profit=150, price=100)
    exit_id = account._open_position(1, "buy", stop_loss=110, take_profit=150, price=120)

    stop_monitor.check_positions(account, 105)

    assert set(account.positions) == {keep_id}
    assert set(account.trade_history) == {exit_id}
    assert account.trade_history[exit_id]["exit_price"] == pytest.approx(105)
    assert money.portfolio_value(account.cash, account.positions, 105) == pytest.approx(
        account.cash + 105
    )


def test_position_without_protection_stays_open_until_manual_exit(account):
    trade_id = account._open_position(1, "buy", price=100)

    for price in [80, 100, 150]:
        stop_monitor.check_positions(account, price)
    assert trade_id in account.positions
    assert account.trade_history == {}

    assert account.exit(trade_id, price=120) is True
    assert trade_id not in account.positions
    assert trade_id in account.trade_history


def test_repeated_monitor_checks_do_not_close_or_credit_twice(account):
    trade_id = account._open_position(1, "buy", stop_loss=90, price=100)
    stop_monitor.check_positions(account, 89)
    cash_after_close = account.cash
    completed_trade = account.trade_history[trade_id].copy()

    stop_monitor.check_positions(account, 80)
    stop_monitor.check_positions(account, 70)

    assert account.positions == {}
    assert account.cash == pytest.approx(cash_after_close)
    assert account.trade_history == {trade_id: completed_trade}
    assert account.exit(trade_id, price=70) is False


def test_account_portfolio_value_before_and_after_exit(account):
    first_id = account._open_position(2, "buy", price=100)
    second_id = account._open_position(1, "buy", price=120)
    starting_cash = 20_000

    before_exit = money.portfolio_value(account.cash, account.positions, 110)
    assert before_exit == pytest.approx(account.cash + 3 * 110)
    assert money.profit_loss(starting_cash, account.cash, account.positions, 110) == pytest.approx(
        before_exit - starting_cash
    )

    assert account.exit(first_id, price=110)
    assert set(account.positions) == {second_id}
    after_exit = money.portfolio_value(account.cash, account.positions, 110)
    assert after_exit == pytest.approx(account.cash + 110)


@pytest.mark.parametrize("level,price", [("stop_loss", 90), ("take_profit", 120)])
def test_protection_trigger_fires_at_exact_boundary(account, level, price):
    levels = {level: price}
    trade_id = account._open_position(1, "buy", price=100, **levels)

    stop_monitor.check_positions(account, price)

    assert trade_id not in account.positions
    assert account.trade_history[trade_id]["exit_price"] == pytest.approx(price)
