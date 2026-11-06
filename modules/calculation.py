import numpy as np

def validate_number(value, allow_zero=False):
    if isinstance(value, bool) or not isinstance(value, (int, float, np.number)):
        return False, "Not a number"
    if np.isnan(value) or np.isinf(value):
        return False, "Not a finite number"
    if value < 0 or (value == 0 and not allow_zero):
        return False, "Must be positive"
    return True, value

def require_number(x,y):
    a,_ = validate_number(x,y)
    if not a:
        raise ValueError(*validate_number(x,y))

def is_number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)

def is_int(x):
    return isinstance(x, int) and not isinstance(x, bool)

def position_value(price, quantity):
    require_number(price, "price")
    require_number(quantity, "quantity")
    return price * quantity

def fee_for_trade(price, quantity, fee_rate):
    require_number(fee_rate, "fee_rate")
    return position_value(price, quantity) * fee_rate

def cost_trade(price, quantity, fee_rate):
    return position_value(price, quantity) + fee_for_trade(price, quantity, fee_rate)

def sale_proceeds(price, quantity, fee_rate):
    return position_value(price, quantity) - fee_for_trade(price, quantity, fee_rate)

def sell(original_cost, price, quantity, fee_rate):
    require_number(original_cost, "original_cost")
    if original_cost == 0:
        raise ValueError("original_cost cannot be zero")

    profit = sale_proceeds(price, quantity, fee_rate) - original_cost
    percent_return = (profit / original_cost) * 100
    return profit, percent_return

def portfolio_value(cash, positions):
    require_number(cash, "cash")
    if not isinstance(positions, list):
        raise TypeError("positions must be a list")

    total = cash
    for position in positions:
        total += position_value(position["price"], position["quantity"])
    return total

def profit_loss(starting_cash, cash, positions):
    require_number(starting_cash, "starting_cash")
    return portfolio_value(cash, positions) - starting_cash

if __name__ == "__main__":
    print(cost_trade(100, 2, 0))