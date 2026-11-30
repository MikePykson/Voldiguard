import numpy as np

from voldiguard import validation as calculation, config
from voldiguard.trading import money
import ccxt
from voldiguard.exchange import exchange as broker
from voldiguard.exchange import (
    current_market_value as _current_market_value,
    precise_amount as _precise_amount,
    precise_price as _precise_price,
)
import datetime as dt
import itertools
import threading

class TradeError(Exception):
    pass

class Account:
    def __init__(self,cash,coin):
        broker.load_markets()
        self.cash = calculation.require_number(cash, False)

        if coin not in broker.symbols:
            raise TradeError(f"Invalid coin {coin}")

        self._ids = itertools.count(1)
        self._lock = threading.Lock()
        self.coin = coin
        self.positions = {}
        self.trade_history = {}

        market = broker.market(self.coin)
        if market.get("percentage") is not True:
            raise TradeError("Percentage-based fees unavailable")
        if market.get("maker") is None or market.get("taker") is None:
            raise TradeError("Trading fee rates unavailable")

        self.maker_fee = market["maker"]
        self.taker_fee = market["taker"]

        self.minimum_amount = market["limits"]["amount"]["min"]
        self.minimum_cost = market["limits"]["cost"]["min"]

    def _open_position(self, amount, side, stop_loss=None, take_profit=None,price=None):
        if price is None:
            price = current_market_value(self.coin)

        valid, value = calculation.validate_list([amount,price])
        if not valid:
            print(value)
            return None

        amount, price = value
        amount = float(broker.amount_to_precision(self.coin, amount))

        if self.minimum_amount is not None and amount < self.minimum_amount:
            print(f"Amount below minimum: {self.minimum_amount}")
            return None

        valid, values = calculation.validate_list([stop_loss,take_profit],False,False,True)
        if not valid:
            print("Invalid Stop loss or Take profit")
            return None
        stop_loss, take_profit = values


        timestamp = dt.datetime.now(dt.timezone.utc).strftime(config.TIME_FORMAT)
        cost = money.position_value(price, amount)

        with self._lock:
            if cost > self.cash:
                print(f"Insufficient cash: {cost} > {self.cash}")
                return None

            if self.minimum_cost is not None and cost < self.minimum_cost:
                print(f"Cost below minimum: {self.minimum_cost}")
                return None

            if side != "buy":
                raise TradeError(f"Unsupported position side: {side}")

            if stop_loss is not None:
                if stop_loss >= price:
                    print(f"Stop loss: {stop_loss} Was higher than current price: {price}")
                    return None
            if take_profit is not None:
                if take_profit <= price:
                    print(f"Take profit: {take_profit} Was lower than current price: {price}")
                    return None

            ## Fee Section
            fee = self.trading_fee_rate(amount,price)

            total_cost = cost + fee["cost"]

            if total_cost > self.cash:
                print("Insufficient cash including fees")
                return None

            trade_id = next(self._ids)
            self.positions[trade_id] = {
                "timestamp": timestamp,
                "amount": amount,
                "type": side,
                "fee": fee,
                "entry_price": price,
                "stop_loss": stop_loss,
                "take_profit": take_profit,
            }

            print(f"----------------------------------\n"
                  f"Position opened at: {timestamp}\n"
                  f"Price: {precise_price(self.coin,price)}\n"
                  f"Amount: {precise_amount(self.coin,amount)}\n"
                  f"Stop Loss: {precise_price(self.coin,stop_loss) if stop_loss is not None else "N/A"}\n"
                  f"Take Profit: {precise_price(self.coin,take_profit) if take_profit is not None else "N/A"}\n"
                  f"----------------------------------")
        self.cash -= total_cost
        return trade_id

    def buy_cash(self, cash=0.0, stop_loss=None, take_profit=None,price=None):
        if price is None:
            price = current_market_value(self.coin)

        valid, value = calculation.validate_list([cash,price])
        if not valid:
            print(value)
            return None
        cash, price = value

        if cash > self.cash:
            print(f"Insufficient cash: {cash} > {self.cash}")
            return None

        fee_multiplier = 1 + self.taker_fee

        amount = cash / (price * fee_multiplier)

        return self._open_position(amount, "buy", stop_loss, take_profit, price)

    def buy(self, amount=0.0, stop_loss=None, take_profit=None):
        return self._open_position(amount, "buy", stop_loss, take_profit)

    def exit(self, trade_id, price=None):
        if price is None:
            price = current_market_value(self.coin)
            if price is None:
                return False

        valid, price_error = calculation.validate_number(price)
        if not valid:
            print(f"Invalid exit price: {price_error}")
            return False
        price = price_error


        with self._lock:
            data = self.positions.get(trade_id)
            if data is None:
                return False

            amount = data["amount"]
            proceeds = amount * price

            gross_profit = money.gross_profit(price, data["entry_price"], amount)
            if not np.isfinite(gross_profit):
                print(f"Position value exceeds supported numerical range")
                return False

            exit_fee = self.trading_fee_rate(amount, price)
            entry_fee = data["fee"]["cost"]

            net_profit = money.net_profit(gross_profit, entry_fee, exit_fee["cost"])

            completed_trade = {
                **data,
                "exit_timestamp": dt.datetime.now(
                    dt.timezone.utc
                ).strftime(config.TIME_FORMAT),
                "exit_fee": exit_fee,
                "exit_price": price,
                "net_profit": net_profit,
                "gross_profit": gross_profit
            }

            self.trade_history[trade_id] = completed_trade
            self.cash += proceeds - exit_fee["cost"]
            del self.positions[trade_id]

            return True

    def shutdown(self):
        for _trade_id in list(self.positions):
            self.exit(_trade_id)

    def trading_fee_rate(self, amount, price, order_type="taker"):
        if order_type == "maker":
            rate = self.maker_fee
        elif order_type == "taker":
            rate = self.taker_fee
        else:
            raise ValueError(f"Invalid fee type: {order_type}")

        if rate is None:
            raise ValueError("Fee rate unavailable")

        return {
            "cost": money.position_value(price, amount) * rate,
            "currency": broker.market(self.coin)["quote"],
            "rate": rate,
            "type": order_type
        }

# Backward-compatible boundaries for existing Account tests that patch `broker`.
# Exchange interactions themselves live in voldiguard.exchange.
def current_market_value(coin):
    return _current_market_value(coin, broker)

def precise_amount(coin, amount):
    return _precise_amount(coin, amount, broker)

def precise_price(coin, price):
    return _precise_price(coin, price, broker)
