from modules.validation import require_number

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

def portfolio_value(cash, positions,current_market_price):
    require_number(cash, "cash")
    if not isinstance(positions, (list,dict)):
        raise TypeError("positions must be a list")

    total = cash
    for trade_id in positions:
        position = positions[trade_id]
        total += position_value(current_market_price, position["amount"])
    return total

def profit_loss(starting_cash, cash, positions):
    require_number(starting_cash, "starting_cash")
    return portfolio_value(cash, positions) - starting_cash

if __name__ == "__main__":
    print(cost_trade(100, 2, 0))