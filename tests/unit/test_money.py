import copy

import pytest
from voldiguard.trading import money


# 1. Standard calculations ---------------------------------------------------

@pytest.mark.parametrize("price, quantity, expected", [
    (100, 2, 200),
    (110, 0.5, 55),
])
def test_position_value(price, quantity, expected):
    result = money.position_value(price, quantity)
    assert result == pytest.approx(expected)


@pytest.mark.parametrize("fee_rate, expected", [
    (0.01, 2),  # 1% of a $200 trade
    (0, 0),     # A zero-fee trade
])
def test_fee_for_trade(fee_rate, expected):
    result = money.fee_for_trade(100, 2, fee_rate)
    assert result == pytest.approx(expected)


def test_cost_trade_includes_entry_fee():
    assert money.cost_trade(100, 2, 0.01) == pytest.approx(202)


def test_sale_proceeds_subtracts_exit_fee():
    assert money.sale_proceeds(100, 2, 0.01) == pytest.approx(198)


def test_sell_returns_profit_and_percentage():#
    profit, percent_return = money.sell(202, 100, 2, 0.01)

    assert profit == pytest.approx(-4)
    assert percent_return == pytest.approx((-4 / 202) * 100)


@pytest.mark.parametrize("exit_price, expected_profit", [
    (120, 35.6),   # $240 - $2.40 exit fee - $202 entry cost
    (90, -23.8),   # $180 - $1.80 exit fee - $202 entry cost
])
def test_sell_handles_market_profit_and_loss(exit_price, expected_profit):
    profit, percent_return = money.sell(202, exit_price, 2, 0.01)

    assert profit == pytest.approx(expected_profit)
    assert percent_return == pytest.approx((expected_profit / 202) * 100)


@pytest.mark.parametrize("exit_price, entry_price, amount, expected", [
    (110, 100, 2, 20),   # Gain
    (90, 100, 2, -20),   # Loss
    (100, 100, 2, 0),    # Break-even before fees
])
def test_gross_profit(exit_price, entry_price, amount, expected):
    assert money.gross_profit(exit_price, entry_price, amount) == pytest.approx(expected)


@pytest.mark.parametrize("gross, entry_fee, exit_fee, expected", [
    (20, 2, 2.2, 15.8),
    (-10, 1, 1, -12),
    (0, 0, 0, 0),
])
def test_net_profit(gross, entry_fee, exit_fee, expected):
    result = money.net_profit(gross, entry_fee, exit_fee)
    assert result == pytest.approx(expected)


def test_net_profit_allows_omitted_fees():
    assert money.net_profit(20) == pytest.approx(20)
    assert money.net_profit(-10) == pytest.approx(-10)


# 2. Portfolio and account-level maths --------------------------------------

def test_portfolio_value_includes_cash_and_positions():
    positions = {
        1: {"amount": 2},
        2: {"amount": 0.5},
    }
    assert money.portfolio_value(500, positions, 100) == pytest.approx(750)


def test_portfolio_value_with_no_positions():
    assert money.portfolio_value(500, {}, 100) == pytest.approx(500)


def test_portfolio_value_allows_zero_cash():
    positions = {1: {"amount": 2}}
    assert money.portfolio_value(0, positions, 100) == pytest.approx(200)
    assert money.portfolio_value(0, {}, 100) == pytest.approx(0)


def test_portfolio_value_multiple_positions_and_numeric_strings():
    positions = {
        1: {"amount": "2"},
        2: {"amount": 0.5},
        3: {"amount": 1},
    }
    assert money.portfolio_value(500, positions, 100) == pytest.approx(850)


def test_profit_loss_uses_starting_cash():
    positions = {1: {"amount": 2}}#
    assert money.profit_loss(500, 400, positions, 150) == pytest.approx(200)


def test_profit_loss_allows_zero_remaining_cash():
    positions = {1: {"amount": 5}}
    assert money.profit_loss(500, 0, positions, 120) == pytest.approx(100)


def test_portfolio_value_does_not_modify_positions():
    positions = {1: {"amount": 2}, 2: {"amount": 0.5}}
    original_positions = copy.deepcopy(positions)

    money.portfolio_value(500, positions, 100)
    money.profit_loss(500, 400, positions, 150)

    assert positions == original_positions

# 3. Input validation -------------------------------------------------------

@pytest.mark.parametrize("quantity", [-1, float("nan"), float("inf")])
def test_position_value_rejects_invalid_quantity(quantity):
    with pytest.raises(ValueError):
        money.position_value(100, quantity)


@pytest.mark.parametrize("price", [-100, float("nan"), float("inf")])
def test_position_value_rejects_invalid_price(price):
    with pytest.raises(ValueError):
        money.position_value(price, 2)


@pytest.mark.parametrize("fee_rate", [-0.01, float("nan"), float("inf")])
def test_fee_for_trade_rejects_invalid_rates(fee_rate):
    with pytest.raises(ValueError):
        money.fee_for_trade(100, 2, fee_rate)


@pytest.mark.parametrize("entry_fee, exit_fee", [
    (-1, 0),
    (0, -1),
])
def test_net_profit_rejects_negative_fees(entry_fee, exit_fee):
    with pytest.raises(ValueError):
        money.net_profit(20, entry_fee, exit_fee)


@pytest.mark.parametrize("positions", [
    None,
    "not a portfolio",
    10,
])
def test_portfolio_value_rejects_invalid_collection(positions):
    with pytest.raises(TypeError):
        money.portfolio_value(500, positions, 100)


def test_portfolio_value_rejects_list_positions():
    positions = []  # Empty lists expose the acceptance bug most clearly.
    with pytest.raises(TypeError):
        money.portfolio_value(500, positions, 100)


def test_portfolio_value_missing_amount_raises_key_error():
    # Current contract: a malformed position with no "amount" is an error.
    with pytest.raises(KeyError):
        money.portfolio_value(500, {1: {}}, 100)


@pytest.mark.parametrize("amount", [-1, "not a number", float("nan")])
def test_portfolio_value_rejects_invalid_position_amount(amount):
    with pytest.raises(ValueError):
        money.portfolio_value(500, {1: {"amount": amount}}, 100)


# 4. Numeric conversion -----------------------------------------------------

def test_position_value_converts_numeric_strings():
    assert money.position_value("100", 2) == pytest.approx(200)


def test_fee_for_trade_converts_numeric_string_rate():
    assert money.fee_for_trade(100, 2, "0.01") == pytest.approx(2)


def test_cost_and_proceeds_convert_numeric_strings():
    assert money.cost_trade("100", "2", "0.01") == pytest.approx(202)
    assert money.sale_proceeds("100", "2", "0.01") == pytest.approx(198)


def test_net_profit_converts_numeric_strings():
    assert money.net_profit("20", "2", "2.2") == pytest.approx(15.8)


# 5. Financial consistency rules (invariants) --------------------------------

@pytest.mark.parametrize("price, quantity, fee_rate", [
    (100, 2, 0.01),
    (500, 0.5, 0.02),
    (10, 100, 0),
])
def test_trade_cost_and_proceeds_are_consistent(price, quantity, fee_rate):
    value = money.position_value(price, quantity)
    fee = money.fee_for_trade(price, quantity, fee_rate)
    cost = money.cost_trade(price, quantity, fee_rate)
    proceeds = money.sale_proceeds(price, quantity, fee_rate)

    assert cost == pytest.approx(value + fee)
    assert proceeds == pytest.approx(value - fee)
    assert cost >= value
    assert proceeds <= value

def test_net_profit_subtracts_both_fees():
    gross = money.gross_profit(110, 100, 2)
    entry_fee = money.fee_for_trade(100, 2, 0.01)
    exit_fee = money.fee_for_trade(110, 2, 0.01)

    assert money.net_profit(gross, entry_fee, exit_fee) == pytest.approx(15.8)

def test_position_value_rejects_result_that_overflows_to_infinity():
    with pytest.raises((ValueError, OverflowError)):
        money.position_value(1e308, 1e308)
