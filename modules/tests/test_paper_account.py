from unittest.mock import patch

import ccxt
import pytest

# The exchange.py function called load_markets on import, so to prevent
# it being called during tests we use patch to temporarily change the value of it to {}
with patch.object(ccxt.kraken, "load_markets", return_value={}):
    from modules import paper_account


class FakeExchange:
    # Fake exchange used to replace the ccxt exchanges functions and variables, i.e. symbols.

    symbols = ["BTC/USD"]

    def load_markets(self):
        return {}

    def market(self, symbol):
        assert symbol == "BTC/USD"
        return {
            "percentage": True,
            "maker": 0.001,
            "taker": 0.002,
            "limits": {"amount": {"min": 0.0001}, "cost": {"min": 10}},
            "quote": "USD",
        }

    # ammount_to_precision in ccxt does as it says and returns it to a precise number as a str
    # so we simplify it

    def amount_to_precision(self, symbol, amount):
        assert symbol == "BTC/USD"
        return str(round(float(amount), 8))

    # Same as precise_to_precision

    def price_to_precision(self, symbol, price):
        assert symbol == "BTC/USD"
        return str(round(float(price), 2))

    # fetch_ticker usualy calls on ccxt to get the current market price of the chosen
    # coin, but instead we change the function so it simply returns the same value,
    # making it much easier to accuratly test with

    def fetch_ticker(self, symbol):
        assert symbol == "BTC/USD"
        return {"last": 100_000.0}

# pytest fixtures allows us to reference back to a class repeatedly without having to call it
# in every individual function that requires it

@pytest.fixture
def fake_exchange(monkeypatch):
    exchange = FakeExchange()
    monkeypatch.setattr(paper_account, "broker", exchange)
    return exchange

# using fixture we create an account we can accurately test against multiple times with a fixed value

@pytest.fixture
def account(fake_exchange):
    return paper_account.Account(20_000, "BTC/USD")

# --- Account creation ---

@pytest.mark.parametrize("cash", ["yes", None, True, -123, 0, float("nan"), float("inf")])
def test_invalid_starting_cash_raises(fake_exchange, cash):
    with pytest.raises(ValueError):
        paper_account.Account(cash, "BTC/USD")


@pytest.mark.parametrize("symbol", ["yes", None, True, 123, -123, 0])
def test_invalid_symbol_raises(fake_exchange, symbol):
    with pytest.raises(paper_account.TradeError):
        paper_account.Account(20_000, symbol)


def test_numeric_string_cash_is_converted(fake_exchange):
    result = paper_account.Account("123", "BTC/USD")
    assert result.cash == pytest.approx(123.0)
    assert isinstance(result.cash, float)


# --- Opening positions: invalid inputs ---

@pytest.mark.parametrize("amount", ["yes", None, True, -123, 0, float("nan"), float("inf")])
def test_invalid_amount_is_rejected_without_exception(account, amount):
    original_cash = account.cash
    # Desired contract: bad input is rejected without creating a position.
    # This may FAIL until amount is validated before CCXT precision formatting.
    assert account._open_position(amount, "buy", price=100_000) is None
    assert account.positions == {}
    assert account.cash == original_cash


@pytest.mark.parametrize("side", ["yes", None, True, "sell", -123, 0])
def test_unsupported_side_raises(account, side):
    with pytest.raises(paper_account.TradeError):
        account._open_position(0.01, side, price=100_000)
    assert account.positions == {}


@pytest.mark.parametrize("price", ["yes", True, -123, 0, float("nan"), float("inf")])
def test_invalid_entry_price_is_rejected(account, price):
    assert account._open_position(0.01, "buy", price=price) is None
    assert account.positions == {}


@pytest.mark.parametrize("field", ["stop_loss", "take_profit"])
@pytest.mark.parametrize("bad_value", ["yes", True, -123, 0, float("nan"), float("inf")])
def test_invalid_protection_prices_are_rejected(account, field, bad_value):
    options = {field: bad_value}
    assert account._open_position(0.01, "buy", price=100_000, **options) is None
    assert account.positions == {}


@pytest.mark.parametrize(
    "options",
    [
        {"stop_loss": 100_000},   # A buy position's stop must be BELOW entry.
        {"stop_loss": 105_000},
        {"take_profit": 100_000},  # Take profit must be ABOVE entry.
        {"take_profit": 95_000},
    ],
)
def test_protection_prices_must_be_on_correct_side(account, options):
    assert account._open_position(0.01, "buy", price=100_000, **options) is None
    assert account.positions == {}


# --- Successful trades and accounting ---

def test_open_position_deducts_cost_and_entry_fee(account):
    initial_cash = account.cash
    trade_id = account._open_position(
        0.01, "buy", stop_loss=90_000, take_profit=110_000, price=100_000
    )
    assert trade_id is not None
    trade = account.positions[trade_id]
    assert trade["amount"] == pytest.approx(0.01)
    assert trade["fee"]["cost"] == pytest.approx(2.0)
    assert account.cash == pytest.approx(initial_cash - 1_002.0)


def test_exit_records_profit_and_reconciles_cash(account):
    initial_cash = account.cash
    trade_id = account._open_position(0.01, "buy", price=100_000)

    assert account.exit(trade_id, price=110_000) is True
    assert trade_id not in account.positions
    assert trade_id in account.trade_history

    trade = account.trade_history[trade_id]
    assert trade["gross_profit"] == pytest.approx(100.0)
    assert trade["net_profit"] == pytest.approx(95.8)  # 100 - 2 entry - 2.2 exit
    assert account.cash == pytest.approx(initial_cash + trade["net_profit"])


def test_exit_nonexistent_position_changes_nothing(account):
    original_cash = account.cash
    assert account.exit(999, price=110_000) is False
    assert account.cash == original_cash
    assert account.trade_history == {}


def test_invalid_exit_price_leaves_position_open(account):
    trade_id = account._open_position(0.01, "buy", price=100_000)
    remaining_cash = account.cash

    assert account.exit(trade_id, price=-1) is False
    assert trade_id in account.positions
    assert account.cash == remaining_cash


def test_cannot_spend_more_than_cash_including_fees(fake_exchange):
    small_account = paper_account.Account(1_000, "BTC/USD")
    assert small_account._open_position(0.01, "buy", price=100_000) is None
    assert small_account.positions == {}
    assert small_account.cash == pytest.approx(1_000)


def test_buy_cash_includes_fees_in_budget(account):
    original_cash = account.cash
    trade_id = account.buy_cash(1_000)
    assert trade_id is not None
    assert original_cash - account.cash <= 1_000 + 0.01


@pytest.mark.parametrize("order_type, expected_rate", [("maker", 0.001), ("taker", 0.002)])
def test_fee_rates(account, order_type, expected_rate):
    fee = account.trading_fee_rate(0.01, 100_000, order_type)
    assert fee["rate"] == pytest.approx(expected_rate)
    assert fee["cost"] == pytest.approx(1_000 * expected_rate)
    assert fee["currency"] == "USD"


def test_invalid_fee_type_raises(account):
    with pytest.raises(ValueError):
        account.trading_fee_rate(0.01, 100_000, "unknown")
