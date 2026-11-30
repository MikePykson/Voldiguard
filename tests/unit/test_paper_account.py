"""Tests for Voldiguard's paper-trading account.
"""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from unittest.mock import patch

import ccxt
import pytest

# exchange.py currently loads markets when it is imported. Suppress that
# external call while importing paper_account. This is a temporary workaround
# until exchange initialization is moved out of import time.
with patch.object(ccxt.kraken, "load_markets", return_value={}):
    from voldiguard.trading import account as paper_account


class FakeExchange:
    """Only the exchange features used by Account, with configurable prices."""

    symbols = ["BTC/USD"]

    def __init__(self):
        self.last_price = 100_000.0
        self.ticker_error = None
        self.market_details = {
            "percentage": True,
            "maker": 0.001,
            "taker": 0.002,
            "limits": {"amount": {"min": 0.0001}, "cost": {"min": 10}},
            "quote": "USD",
        }

    def load_markets(self):
        return {}

    def market(self, symbol):
        assert symbol == "BTC/USD"
        return self.market_details

    def amount_to_precision(self, symbol, amount):
        assert symbol == "BTC/USD"
        # A deliberately simple approximation, not CCXT's full precision logic.
        return str(round(float(amount), 8))

    def price_to_precision(self, symbol, price):
        assert symbol == "BTC/USD"
        return str(round(float(price), 2))

    def fetch_ticker(self, symbol):
        assert symbol == "BTC/USD"
        if self.ticker_error is not None:
            raise self.ticker_error
        return {"last": self.last_price}


@pytest.fixture
def fake_exchange(monkeypatch):
    exchange = FakeExchange()
    monkeypatch.setattr(paper_account, "broker", exchange)
    return exchange


@pytest.fixture
def account(fake_exchange):
    # A fresh instance for EACH test that requests `account`.
    return paper_account.Account(20_000, "BTC/USD")


def account_state(account):
    """Take an independent snapshot of everything a rejected trade must preserve."""
    return deepcopy((account.cash, account.positions, account.trade_history))


def assert_state_unchanged(account, before):
    assert (account.cash, account.positions, account.trade_history) == before


# ---------------------------------------------------------------------------
# 1. ACCOUNT CREATION AND EXCHANGE CONFIGURATION
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("cash", ["yes", None, True, -123, 0, float("nan"), float("inf")])
def test_invalid_starting_cash_raises(fake_exchange, cash):
    with pytest.raises(ValueError):
        paper_account.Account(cash, "BTC/USD")


@pytest.mark.parametrize("symbol", ["yes", None, True, 123, -123, 0])
def test_invalid_symbol_raises(fake_exchange, symbol):
    with pytest.raises(paper_account.TradeError):
        paper_account.Account(20_000, symbol)


@pytest.mark.parametrize("starting_cash", ["123", 123.0, 123])
def test_starting_cash_is_normalized(fake_exchange, starting_cash):
    result = paper_account.Account(starting_cash, "BTC/USD")
    assert result.cash == pytest.approx(123.0)
    assert isinstance(result.cash, (int, float))


def test_new_account_starts_empty(account):
    assert account.cash == pytest.approx(20_000)
    assert account.coin == "BTC/USD"
    assert account.positions == {}
    assert account.trade_history == {}


def test_account_reads_exchange_fee_rates_and_limits(account):
    assert account.maker_fee == pytest.approx(0.001)
    assert account.taker_fee == pytest.approx(0.002)
    assert account.minimum_amount == pytest.approx(0.0001)
    assert account.minimum_cost == pytest.approx(10)


def test_new_accounts_have_independent_state(fake_exchange):
    first = paper_account.Account(20_000, "BTC/USD")
    second = paper_account.Account(20_000, "BTC/USD")
    trade_id = first._open_position(0.01, "buy", price=100_000)
    assert trade_id is not None
    assert second.cash == pytest.approx(20_000)
    assert second.positions == {}
    assert second.trade_history == {}


def test_exchange_requires_percentage_fees(fake_exchange):
    fake_exchange.market_details["percentage"] = False
    with pytest.raises(paper_account.TradeError):
        paper_account.Account(20_000, "BTC/USD")


@pytest.mark.parametrize("missing_fee", ["maker", "taker"])
def test_exchange_requires_both_fee_rates(fake_exchange, missing_fee):
    fake_exchange.market_details[missing_fee] = None
    with pytest.raises(paper_account.TradeError):
        paper_account.Account(20_000, "BTC/USD")


# ---------------------------------------------------------------------------
# 2. MARKET PRICE LOOKUPS AND PRECISION HELPERS
# ---------------------------------------------------------------------------

def test_current_market_value_uses_fake_ticker(fake_exchange):
    fake_exchange.last_price = 95_000.0
    assert paper_account.current_market_value("BTC/USD") == pytest.approx(95_000)


def test_current_market_value_handles_ccxt_network_error(fake_exchange):
    fake_exchange.ticker_error = ccxt.NetworkError("temporary outage")
    assert paper_account.current_market_value("BTC/USD") is None


def test_precision_helpers_delegate_to_exchange(fake_exchange):
    assert paper_account.precise_amount("BTC/USD", 0.123456789) == pytest.approx(0.12345679)
    assert paper_account.precise_price("BTC/USD", 100_000.126) == pytest.approx(100_000.13)


# ---------------------------------------------------------------------------
# 3. REJECTED OPEN ORDERS: THE ACCOUNT MUST NOT CHANGE
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("amount", ["yes", None, True, -123, 0, float("nan"), float("inf")])
def test_invalid_amount_is_rejected_without_exception(account, amount):
    # DESIRED: validation happens BEFORE amount_to_precision(float(amount)).
    before = account_state(account)
    assert account._open_position(amount, "buy", price=100_000) is None
    assert_state_unchanged(account, before)


@pytest.mark.parametrize("side", ["yes", None, True, "sell", -123, 0])
def test_unsupported_side_raises_and_preserves_state(account, side):
    before = account_state(account)
    with pytest.raises(paper_account.TradeError):
        account._open_position(0.01, side, price=100_000)
    assert_state_unchanged(account, before)


@pytest.mark.parametrize("price", ["yes", True, -123, 0, float("nan"), float("inf")])
def test_invalid_entry_price_is_rejected(account, price):
    before = account_state(account)
    assert account._open_position(0.01, "buy", price=price) is None
    assert_state_unchanged(account, before)


@pytest.mark.parametrize("field", ["stop_loss", "take_profit"])
@pytest.mark.parametrize("bad_value", ["yes", True, -123, 0, float("nan"), float("inf")])
def test_invalid_protection_prices_are_rejected(account, field, bad_value):
    before = account_state(account)
    assert account._open_position(0.01, "buy", price=100_000, **{field: bad_value}) is None
    assert_state_unchanged(account, before)


@pytest.mark.parametrize("options", [
    {"stop_loss": 100_000},
    {"stop_loss": 105_000},
    {"take_profit": 100_000},
    {"take_profit": 95_000},
    {"stop_loss": 105_000, "take_profit": 110_000},
    {"stop_loss": 90_000, "take_profit": 95_000},
])
def test_protection_prices_must_be_on_correct_side(account, options):
    before = account_state(account)
    assert account._open_position(0.01, "buy", price=100_000, **options) is None
    assert_state_unchanged(account, before)


@pytest.mark.parametrize("amount", [0.00009999, 0.000000001])
def test_minimum_amount_is_enforced(account, amount):
    before = account_state(account)
    assert account._open_position(amount, "buy", price=100_000) is None
    assert_state_unchanged(account, before)


def test_minimum_amount_boundary_is_accepted(account):
    # 0.0001 BTC * $100,000 = $10, meeting both minimums exactly.
    trade_id = account._open_position(0.0001, "buy", price=100_000)
    assert trade_id is not None
    assert account.positions[trade_id]["amount"] == pytest.approx(0.0001)


def test_minimum_cost_is_enforced_even_when_amount_is_valid(account):
    before = account_state(account)
    # Amount meets minimum, but 0.0001 * 99,000 = $9.90 < $10 minimum.
    assert account._open_position(0.0001, "buy", price=99_000) is None
    assert_state_unchanged(account, before)


def test_order_cost_equal_to_minimum_is_accepted(account):
    trade_id = account._open_position(0.0002, "buy", price=50_000)
    assert trade_id is not None  # exactly $10 before fees


def test_cannot_spend_more_than_cash_including_fees(fake_exchange):
    small = paper_account.Account(1_000, "BTC/USD")
    before = account_state(small)
    assert small._open_position(0.01, "buy", price=100_000) is None
    assert_state_unchanged(small, before)


def test_insufficient_cash_after_fee_is_rejected(fake_exchange):
    # Entry value is $1,000, but the 0.2% entry fee makes total $1,002.
    small = paper_account.Account(1_001.99, "BTC/USD")
    before = account_state(small)
    assert small._open_position(0.01, "buy", price=100_000) is None
    assert_state_unchanged(small, before)


def test_exactly_enough_cash_including_fee_is_accepted(fake_exchange):
    small = paper_account.Account(1_002, "BTC/USD")
    trade_id = small._open_position(0.01, "buy", price=100_000)
    assert trade_id is not None
    assert small.cash == pytest.approx(0)


def test_rejected_trade_does_not_consume_next_trade_id(account):
    assert account._open_position(0, "buy", price=100_000) is None
    first_id = account._open_position(0.01, "buy", price=100_000)
    assert first_id == 1


# ---------------------------------------------------------------------------
# 4. SUCCESSFUL OPEN ORDERS AND THEIR ACCOUNTING
# ---------------------------------------------------------------------------

def test_open_position_deducts_cost_and_entry_fee(account):
    starting_cash = account.cash
    trade_id = account._open_position(
        0.01, "buy", stop_loss=90_000, take_profit=110_000, price=100_000
    )
    assert trade_id is not None
    trade = account.positions[trade_id]
    assert trade["amount"] == pytest.approx(0.01)
    assert trade["fee"]["cost"] == pytest.approx(2)
    assert trade["fee"]["rate"] == pytest.approx(0.002)
    assert trade["type"] == "buy"
    assert trade["entry_price"] == pytest.approx(100_000)
    assert trade["stop_loss"] == pytest.approx(90_000)
    assert trade["take_profit"] == pytest.approx(110_000)
    assert isinstance(trade["timestamp"], str) and trade["timestamp"]
    assert account.cash == pytest.approx(starting_cash - 1_002)
    assert account.trade_history == {}


def test_open_position_uses_ticker_when_no_price_is_given(account, fake_exchange):
    fake_exchange.last_price = 95_000
    trade_id = account._open_position(0.01, "buy")
    assert trade_id is not None
    assert account.positions[trade_id]["entry_price"] == pytest.approx(95_000)
    assert account.cash == pytest.approx(20_000 - 951.90)


def test_open_position_accepts_numeric_string_amount(account):
    trade_id = account._open_position("0.01", "buy", price=100_000)
    assert trade_id is not None
    assert account.positions[trade_id]["amount"] == pytest.approx(0.01)


def test_open_position_accepts_numeric_string_price(account):
    # DESIRED: use the number returned by validation, not the original string.
    trade_id = account._open_position(0.01, "buy", price="100000")
    assert trade_id is not None
    assert account.positions[trade_id]["entry_price"] == pytest.approx(100_000)
    assert account.cash == pytest.approx(18_998)


@pytest.mark.parametrize("field, value", [("stop_loss", "90000"), ("take_profit", "110000")])
def test_open_position_accepts_numeric_string_protection_prices(account, field, value):
    # DESIRED: numeric strings are normalized before comparing with price.
    trade_id = account._open_position(0.01, "buy", price=100_000, **{field: value})
    assert trade_id is not None
    assert account.positions[trade_id][field] == pytest.approx(float(value))

def test_multiple_positions_have_unique_ids_and_independent_data(account):
    first = account._open_position(0.01, "buy", price=100_000)
    second = account._open_position(0.02, "buy", price=100_000)
    assert first != second
    assert set(account.positions) == {first, second}
    assert account.positions[first]["amount"] == pytest.approx(0.01)
    assert account.positions[second]["amount"] == pytest.approx(0.02)
    assert account.cash == pytest.approx(20_000 - 1_002 - 2_004)


def test_amount_precision_is_applied_before_accounting(account):
    trade_id = account._open_position(0.010000004, "buy", price=100_000)
    assert trade_id is not None
    assert account.positions[trade_id]["amount"] == pytest.approx(0.01)
    assert account.cash == pytest.approx(18_998)


def test_valid_protection_prices_just_outside_entry_are_accepted(account):
    trade_id = account._open_position(
        0.01, "buy", price=100_000,
        stop_loss=99_999, take_profit=100_001,
    )
    assert trade_id is not None
    assert account.positions[trade_id]["stop_loss"] == pytest.approx(99_999)
    assert account.positions[trade_id]["take_profit"] == pytest.approx(100_001)


def test_open_fee_failure_does_not_partially_create_trade(account, monkeypatch):
    before = account_state(account)

    def fail_fee(*args, **kwargs):
        raise ValueError("simulated fee failure")

    monkeypatch.setattr(account, "trading_fee_rate", fail_fee)
    with pytest.raises(ValueError, match="simulated fee failure"):
        account._open_position(0.01, "buy", price=100_000)
    assert_state_unchanged(account, before)


def test_opening_trade_does_not_rewrite_previous_trade(account):
    first = account._open_position(0.01, "buy", price=100_000)
    previous = deepcopy(account.positions[first])
    account._open_position(0.02, "buy", price=100_000)
    assert account.positions[first] == previous


# ---------------------------------------------------------------------------
# 5. buy() AND buy_cash() WRAPPERS
# ---------------------------------------------------------------------------

def test_buy_uses_current_market_price(account, fake_exchange):
    fake_exchange.last_price = 90_000
    trade_id = account.buy(0.01)
    assert trade_id is not None
    assert account.positions[trade_id]["entry_price"] == pytest.approx(90_000)


def test_buy_with_protection_prices_preserves_them(account):
    trade_id = account.buy(0.01, stop_loss=90_000, take_profit=110_000)
    assert trade_id is not None
    assert account.positions[trade_id]["stop_loss"] == pytest.approx(90_000)
    assert account.positions[trade_id]["take_profit"] == pytest.approx(110_000)


@pytest.mark.parametrize("cash", ["yes", None, True, -1, 0, float("nan"), float("inf")])
def test_buy_cash_rejects_bad_budget(account, cash):
    before = account_state(account)
    assert account.buy_cash(cash) is None
    assert_state_unchanged(account, before)


def test_buy_cash_rejects_budget_bigger_than_balance(account):
    before = account_state(account)
    assert account.buy_cash(20_001) is None
    assert_state_unchanged(account, before)


def test_buy_cash_rejects_budget_below_minimum_order_cost(account):
    before = account_state(account)
    assert account.buy_cash(5) is None
    assert_state_unchanged(account, before)


@pytest.mark.parametrize("budget", [100, 1_000, 5_000])
def test_buy_cash_includes_fees_in_budget(account, budget):
    initial_cash = account.cash
    trade_id = account.buy_cash(budget)
    assert trade_id is not None
    spent = initial_cash - account.cash
    assert spent > 0
    # FakeExchange uses round(), so permit a tiny precision-related difference.
    assert spent <= budget + 0.01
    assert account.positions[trade_id]["amount"] > 0


def test_buy_cash_accepts_numeric_string_budget(account):
    # DESIRED: the validated value should be used for comparisons/division.
    trade_id = account.buy_cash("1000")
    assert trade_id is not None
    assert 0 < 20_000 - account.cash <= 1_000.01


def test_buy_cash_uses_current_ticker_price(account, fake_exchange):
    fake_exchange.last_price = 50_000
    trade_id = account.buy_cash(1_000)
    assert trade_id is not None
    assert account.positions[trade_id]["entry_price"] == pytest.approx(50_000)


@pytest.mark.parametrize("method", ["buy", "buy_cash"])
def test_network_error_on_market_lookup_preserves_state(account, fake_exchange, method):
    fake_exchange.ticker_error = ccxt.NetworkError("offline")
    before = account_state(account)
    assert getattr(account, method)(0.01 if method == "buy" else 1_000) is None
    assert_state_unchanged(account, before)


def test_missing_ticker_price_prevents_buy(account, fake_exchange):
    fake_exchange.last_price = None
    before = account_state(account)
    assert account.buy(0.01) is None
    assert_state_unchanged(account, before)


# ---------------------------------------------------------------------------
# 6. CLOSING POSITIONS: PROFITS, FEES, STATE AND HISTORY
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("exit_price, gross, net", [
    (110_000, 100, 95.8),    # gain: entry fee $2; exit fee $2.20
    (100_000, 0, -4.0),      # flat market, but both trading fees still apply
    (90_000, -100, -103.8),  # loss: entry fee $2; exit fee $1.80
])
def test_exit_pnl_and_cash_reconciliation(account, exit_price, gross, net):
    starting_cash = account.cash
    trade_id = account._open_position(0.01, "buy", price=100_000)
    assert account.exit(trade_id, price=exit_price) is True
    assert trade_id not in account.positions
    assert trade_id in account.trade_history

    trade = account.trade_history[trade_id]
    assert trade["gross_profit"] == pytest.approx(gross)
    assert trade["net_profit"] == pytest.approx(net)
    assert trade["exit_price"] == pytest.approx(exit_price)
    assert trade["exit_fee"]["cost"] == pytest.approx(0.01 * exit_price * 0.002)
    assert trade["net_profit"] == pytest.approx(
        trade["gross_profit"] - trade["fee"]["cost"] - trade["exit_fee"]["cost"]
    )
    assert account.cash == pytest.approx(starting_cash + net)
    assert isinstance(trade["exit_timestamp"], str) and trade["exit_timestamp"]


def test_exit_nonexistent_position_changes_nothing(account):
    before = account_state(account)
    assert account.exit(999, price=110_000) is False
    assert_state_unchanged(account, before)


@pytest.mark.parametrize("invalid_price", ["yes", True, -1, 0, float("nan"), float("inf")])
def test_invalid_exit_price_leaves_position_open(account, invalid_price):
    trade_id = account._open_position(0.01, "buy", price=100_000)
    before = account_state(account)
    assert account.exit(trade_id, price=invalid_price) is False
    assert_state_unchanged(account, before)


def test_exit_uses_ticker_when_no_price_is_given(account, fake_exchange):
    trade_id = account._open_position(0.01, "buy", price=100_000)
    fake_exchange.last_price = 110_000
    assert account.exit(trade_id) is True
    assert account.trade_history[trade_id]["exit_price"] == pytest.approx(110_000)


def test_exit_accepts_numeric_string_price(account):
    # DESIRED: normalized price, rather than string, reaches fee calculations.
    trade_id = account._open_position(0.01, "buy", price=100_000)
    assert account.exit(trade_id, price="110000") is True
    assert account.trade_history[trade_id]["net_profit"] == pytest.approx(95.8)


def test_exit_network_error_preserves_open_position(account, fake_exchange):
    trade_id = account._open_position(0.01, "buy", price=100_000)
    fake_exchange.ticker_error = ccxt.NetworkError("offline")
    before = account_state(account)
    assert account.exit(trade_id) is False
    assert_state_unchanged(account, before)


def test_exit_missing_ticker_price_preserves_open_position(account, fake_exchange):
    trade_id = account._open_position(0.01, "buy", price=100_000)
    fake_exchange.last_price = None
    before = account_state(account)
    assert account.exit(trade_id) is False
    assert_state_unchanged(account, before)


def test_exiting_twice_never_credits_cash_twice(account):
    trade_id = account._open_position(0.01, "buy", price=100_000)
    assert account.exit(trade_id, price=110_000) is True
    after_first_exit = account_state(account)
    assert account.exit(trade_id, price=110_000) is False
    assert_state_unchanged(account, after_first_exit)
    assert len(account.trade_history) == 1


def test_exiting_one_of_two_positions_preserves_the_other(account):
    first_id = account._open_position(0.01, "buy", price=100_000)
    second_id = account._open_position(0.02, "buy", price=100_000)
    second_before = deepcopy(account.positions[second_id])

    assert account.exit(first_id, price=110_000) is True
    assert set(account.positions) == {second_id}
    assert account.positions[second_id] == second_before
    assert set(account.trade_history) == {first_id}
    assert account.cash == pytest.approx(20_000 - 2_004 + 95.8)


def test_two_exits_reconcile_total_realized_profit(account):
    starting_cash = account.cash
    first = account._open_position(0.01, "buy", price=100_000)
    second = account._open_position(0.02, "buy", price=100_000)
    assert account.exit(first, price=110_000) is True
    assert account.exit(second, price=90_000) is True
    total_realized = sum(t["net_profit"] for t in account.trade_history.values())
    assert account.cash == pytest.approx(starting_cash + total_realized)
    assert account.positions == {}
    assert len(account.trade_history) == 2


def test_completed_trade_keeps_original_entry_information(account):
    trade_id = account._open_position(
        0.01, "buy", stop_loss=90_000, take_profit=110_000, price=100_000
    )
    entry = deepcopy(account.positions[trade_id])
    account.exit(trade_id, price=105_000)
    completed = account.trade_history[trade_id]
    for key, value in entry.items():
        assert completed[key] == value


def test_failed_exit_fee_calculation_does_not_partially_close(account, monkeypatch):
    trade_id = account._open_position(0.01, "buy", price=100_000)
    before = account_state(account)

    def fail_fee(*args, **kwargs):
        raise ValueError("simulated fee failure")

    monkeypatch.setattr(account, "trading_fee_rate", fail_fee)
    with pytest.raises(ValueError, match="simulated fee failure"):
        account.exit(trade_id, price=110_000)
    assert_state_unchanged(account, before)


# ---------------------------------------------------------------------------
# 7. FEE CALCULATIONS
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("order_type, expected_rate", [("maker", 0.001), ("taker", 0.002)])
def test_fee_rates(account, order_type, expected_rate):
    fee = account.trading_fee_rate(0.01, 100_000, order_type)
    assert fee["rate"] == pytest.approx(expected_rate)
    assert fee["cost"] == pytest.approx(1_000 * expected_rate)
    assert fee["currency"] == "USD"
    assert fee["type"] == order_type


def test_default_fee_type_is_taker(account):
    fee = account.trading_fee_rate(0.01, 100_000)
    assert fee["rate"] == pytest.approx(account.taker_fee)
    assert fee["type"] == "taker"


@pytest.mark.parametrize("bad_order_type", ["unknown", "limit", None, True])
def test_invalid_fee_type_raises(account, bad_order_type):
    with pytest.raises(ValueError):
        account.trading_fee_rate(0.01, 100_000, bad_order_type)


def test_fee_calculation_rejects_overflowed_result(account):
    # DESIRED: both inputs are finite, but their product exceeds float range.
    with pytest.raises((ValueError,OverflowError)):
        account.trading_fee_rate(1e308, 2)


def test_zero_fee_exchange_does_not_charge_fees(fake_exchange):
    fake_exchange.market_details["maker"] = 0
    fake_exchange.market_details["taker"] = 0
    free = paper_account.Account(20_000, "BTC/USD")
    trade_id = free._open_position(0.01, "buy", price=100_000)
    assert trade_id is not None
    assert free.cash == pytest.approx(19_000)
    assert free.exit(trade_id, price=110_000) is True
    assert free.trade_history[trade_id]["net_profit"] == pytest.approx(100)
    assert free.cash == pytest.approx(20_100)


# ---------------------------------------------------------------------------
# 8. SHUTDOWN AND POSITION CLEANUP
# ---------------------------------------------------------------------------

def test_shutdown_closes_all_positions_at_current_price(account, fake_exchange):
    first = account._open_position(0.01, "buy", price=100_000)
    second = account._open_position(0.02, "buy", price=100_000)
    fake_exchange.last_price = 110_000

    account.shutdown()
    assert account.positions == {}
    assert set(account.trade_history) == {first, second}
    total_profit = sum(x["net_profit"] for x in account.trade_history.values())
    assert account.cash == pytest.approx(20_000 + total_profit)


def test_shutdown_with_no_open_positions_changes_nothing(account):
    before = account_state(account)
    account.shutdown()
    assert_state_unchanged(account, before)


def test_shutdown_with_network_error_does_not_lose_positions(account, fake_exchange):
    trade_id = account._open_position(0.01, "buy", price=100_000)
    before = account_state(account)
    fake_exchange.ticker_error = ccxt.NetworkError("offline")
    account.shutdown()
    assert_state_unchanged(account, before)
    assert trade_id in account.positions


# ---------------------------------------------------------------------------
# 9. CONCURRENCY (ADVANCED: run these after learning fixtures/mocking)
# ---------------------------------------------------------------------------

def test_concurrent_opening_cannot_overspend(fake_exchange):
    limited = paper_account.Account(5_000, "BTC/USD")

    def open_one(_):
        return limited._open_position(0.01, "buy", price=100_000)

    with ThreadPoolExecutor(max_workers=8) as pool:
        trade_ids = list(pool.map(open_one, range(10)))

    successful_ids = [trade_id for trade_id in trade_ids if trade_id is not None]
    assert len(successful_ids) == 4  # each trade costs $1,002
    assert len(set(successful_ids)) == 4
    assert len(limited.positions) == 4
    assert limited.cash == pytest.approx(5_000 - 4 * 1_002)
    assert limited.cash >= 0


def test_concurrent_exits_credit_proceeds_once(account):
    trade_id = account._open_position(0.01, "buy", price=100_000)

    def exit_once(_):
        return account.exit(trade_id, price=110_000)

    with ThreadPoolExecutor(max_workers=8) as pool:
        outcomes = list(pool.map(exit_once, range(10)))

    assert outcomes.count(True) == 1
    assert outcomes.count(False) == 9
    assert account.cash == pytest.approx(20_095.8)
    assert len(account.trade_history) == 1
    assert account.positions == {}


# ---------------------------------------------------------------------------
# 10. SAFETY / ATOMICITY REGRESSION TEST
# ---------------------------------------------------------------------------

def test_exit_overflow_preserves_account(account):
    trade_id = account._open_position(
        2, "buy", price=100
    )

    original_cash = account.cash

    result = account.exit(trade_id, price=1e308)

    assert result is False
    assert account.cash == original_cash
    assert trade_id in account.positions
    assert account.trade_history == {}

@pytest.mark.xfail(reason="Presentation refactoring planned")
def test_open_ledger_is_unchanged_if_display_formatting_fails(account, monkeypatch):
    # DESIRED: output formatting must not leave a half-completed operation.
    # Current Account changes the balance and positions before printing the
    # formatted confirmation. This may expose an atomicity / design problem.
    before = account_state(account)

    def fail_format(*args, **kwargs):
        raise RuntimeError("simulated formatting failure")

    monkeypatch.setattr(paper_account, "precise_price", fail_format)
    with pytest.raises(RuntimeError, match="simulated formatting failure"):
        account._open_position(0.01, "buy", price=100_000)
    assert_state_unchanged(account, before)
