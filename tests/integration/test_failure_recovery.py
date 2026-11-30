"""Integration: failure handling across exchange, account, fees and monitor.

Financial failure paths must preserve cash, open positions and trade history.
The known display-formatting gap is marked xfail and documented separately.
"""

from copy import deepcopy

import ccxt
import pytest

from voldiguard.trading import stop_monitor, account as paper_account
from voldiguard.data import market_data


def snapshot(account):
    return deepcopy((account.cash, account.positions, account.trade_history))


def assert_unchanged(account, before):
    assert (account.cash, account.positions, account.trade_history) == before


@pytest.mark.parametrize("amount,price", [
    (0.01, 100),       # $1 below exchange minimum cost
    (300, 100),        # exceeds starting balance
    (0.01, -100),      # invalid price
])
def test_rejected_trade_preserves_full_ledger(account, amount, price):
    before = snapshot(account)

    assert account._open_position(amount, "buy", price=price) is None
    assert_unchanged(account, before)


def test_unsupported_trade_side_raises_without_mutating_ledger(account):
    before = snapshot(account)

    with pytest.raises(paper_account.TradeError):
        account._open_position(1, "sell", price=100)

    assert_unchanged(account, before)


def test_market_data_api_failure_does_not_modify_account(exchange_stub, account):
    before = snapshot(account)
    exchange_stub.ohlcv_error = ccxt.NetworkError("simulated API outage")

    # Numeric string is deliberately valid and converted in market_data.
    with pytest.raises(ccxt.NetworkError):
        market_data.ohlcv_data("BTC/USD", "1m", "2")

    assert_unchanged(account, before)
    assert exchange_stub.ohlcv_calls == [("BTC/USD", "1m", 2, None)]


def test_failed_ticker_lookup_prevents_cash_purchase(exchange_stub, account):
    before = snapshot(account)
    exchange_stub.ticker_error = ccxt.NetworkError("temporary outage")

    result = account.buy_cash(1_000)  # no price supplied -> uses fake ticker

    assert result is None
    assert exchange_stub.ticker_calls == ["BTC/USD"]
    assert_unchanged(account, before)


def test_invalid_exit_price_can_be_retried_without_losing_position(account):
    trade_id = account._open_position(1, "buy", stop_loss=90, price=100)
    before = snapshot(account)

    assert account.exit(trade_id, price=-1) is False
    assert_unchanged(account, before)
    stop_monitor.check_positions(account, 90)
    assert trade_id not in account.positions
    assert trade_id in account.trade_history


def test_failure_during_exit_fee_calculation_preserves_account(account, monkeypatch):
    trade_id = account._open_position(1, "buy", price=100)
    before = snapshot(account)

    def failed_fee_calculation(*args, **kwargs):
        raise ValueError("simulated fee error")

    monkeypatch.setattr(account, "trading_fee_rate", failed_fee_calculation)
    with pytest.raises(ValueError, match="simulated fee error"):
        account.exit(trade_id, price=120)

    assert_unchanged(account, before)


def test_huge_exit_price_cannot_write_infinite_balance(account):
    trade_id = account._open_position(2, "buy", price=100)
    before = snapshot(account)

    assert account.exit(trade_id, price=1e308) is False
    assert_unchanged(account, before)


@pytest.mark.xfail(
    strict=True,
    reason="Known deferred design issue: display formatting occurs after opening ledger is modified",
)
def test_known_gap_display_formatting_failure_must_not_leave_partial_open(
    account, monkeypatch
):
    """Backlog item: don't mistake this XFAIL for an ordinary passing test."""
    before = snapshot(account)

    def broken_format(*args, **kwargs):
        raise RuntimeError("simulated display formatting failure")

    monkeypatch.setattr(paper_account, "precise_price", broken_format)
    with pytest.raises(RuntimeError, match="simulated display formatting failure"):
        account._open_position(1, "buy", price=100)

    assert_unchanged(account, before)
