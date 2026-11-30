from voldiguard.validation import require_number
import numpy as np

def position_value(price, quantity):
    price, quantity = require_number([price, quantity])

    result = price * quantity

    if not np.isfinite(result):
        raise ValueError("Position value exceeds supported numerical range")

    return result

def fee_for_trade(price, quantity, fee_rate):
    price, quantity = require_number([price, quantity])
    fee_rate = require_number(fee_rate,True)

    return position_value(price, quantity) * fee_rate

def cost_trade(price, quantity, fee_rate):
    price, quantity = require_number([price, quantity])

    return position_value(price, quantity) + fee_for_trade(price, quantity, fee_rate)

def sale_proceeds(price, quantity, fee_rate):
    price, quantity = require_number([price, quantity])

    return position_value(price, quantity) - fee_for_trade(price, quantity, fee_rate)

def sell(original_cost, price, quantity, fee_rate):
    price, quantity, original_cost = require_number([price, quantity,original_cost])

    profit = sale_proceeds(price, quantity, fee_rate) - original_cost
    percent_return = (profit / original_cost) * 100
    return profit, percent_return

def portfolio_value(cash, positions,current_market_price):
    cash = require_number(cash,True,False)
    current_market_price = require_number(current_market_price)
    if not isinstance(positions, dict):
        raise TypeError("positions must be a list")#

    total = cash
    for trade_id in positions:
        position = positions[trade_id]
        total += position_value(current_market_price, position["amount"])
    return total

def profit_loss(starting_cash, cash, positions,current_market_price):
    starting_cash,current_market_price =  require_number([starting_cash,current_market_price])
    cash = require_number(cash,True)

    return portfolio_value(cash, positions,current_market_price) - starting_cash

def gross_profit(price,entry_price,amount):
    price,entry_price,amount = require_number([price,entry_price,amount])

    return (price - entry_price) * amount

def net_profit(gross,entry_fee=0,exit_fee=0):
    entry_fee, exit_fee = require_number([entry_fee,exit_fee],True,False)
    gross = require_number(gross,True,True)

    return gross - entry_fee - exit_fee

if __name__ == "__main__":
    print(cost_trade(100, 2, 0))