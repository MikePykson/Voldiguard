from modules import validation as calculation,money,settings as config
import ccxt
from modules.exchange import exchange as broker
import datetime as dt
import itertools
import threading

class TradeError(Exception):
    pass

class Account:
    def __init__(self,cash,coin):
        broker.load_markets()
        calculation.require_number(cash,False)

        if coin not in broker.symbols:
            raise TradeError(f"Invalid coin {coin}")

        self._ids = itertools.count(1)
        self._lock = threading.Lock()
        self.coin = coin
        self.positions = {}
        self.cash = cash

        market = broker.market(self.coin)
        self.maker_fee = market["maker"]
        self.taker_fee = market["taker"]

    def _open_position(self, amount, side, stop_loss=None, take_profit=None,price=None):
        valid, error = calculation.validate_number(amount)
        if not valid:
            print(f"Invalid amount: {amount}: {error}")
            return None

        if price is None:
            price = current_market_value(self.coin)
            if price is None:
                return None

        for name, value in {"Stop loss": stop_loss, "Take profit": take_profit}.items():
            if value is not None:
                valid, error = calculation.validate_number(value)
                if not valid:
                    print(f"Invalid {name}: {value}: {error}")
                    return None

        timestamp = dt.datetime.now(dt.timezone.utc).strftime(config.TIME_FORMAT)
        cost = amount * price

        with self._lock:
            if cost > self.cash:
                print(f"Insufficient cash: {cost} > {self.cash}")
                return None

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
            self.cash -= total_cost

            print(f"----------------------------------\n"
                  f"Position opened at: {timestamp}\n"
                  f"Price: {precise_price(self.coin,price)}\n"
                  f"Amount: {precise_amount(self.coin,amount)}\n"
                  f"Stop Loss: {precise_price(self.coin,stop_loss) if stop_loss is not None else "N/A"}\n"
                  f"Take Profit: {precise_price(self.coin,take_profit) if take_profit is not None else "N/A"}\n"
                  f"----------------------------------")

        return trade_id

    def buy_cash(self, cash=0.0, stop_loss=None, take_profit=None):
        valid, error = calculation.validate_number(cash)

        if not valid:
            print(f"Invalid cash amount: {error}")
            return None

        if cash > self.cash:
            print(f"Insufficient cash: {cash} > {self.cash}")
            return None

        price = current_market_value(self.coin)
        if price is None:
            return None

        fee_multiplier = 1 + self.taker_fee

        amount = cash / (price * fee_multiplier)

        amount = float(
            broker.amount_to_precision(self.coin, amount)
        )

        return self._open_position(
            amount, "buy", stop_loss, take_profit, price
        )

    def buy(self, amount=0.0, stop_loss=None, take_profit=None):
        return self._open_position(amount, "buy", stop_loss, take_profit)

    def exit(self, trade_id, price=None):
        if price is None:
            price = current_market_value(self.coin)
            if price is None:
                return False

        if not isinstance(price, (int, float)) or not (0 < price < float("inf")):
            return False

        with self._lock:
            data = self.positions.get(trade_id)
            if data is None:
                return False

            proceeds = data["amount"] * price
            fee = self.trading_fee_rate(data["amount"], price)

            self.cash += proceeds - fee["cost"]

            del self.positions[trade_id]
            return True

    def shutdown(self):
        for trade_id in list(self.positions):
            self.exit(trade_id)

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
            "cost": amount * price * rate,
            "currency": broker.market(self.coin)["quote"],
            "rate": rate,
            "type": order_type
        }


def current_market_value(coin):
    try:
        tick = broker.fetch_ticker(coin)["last"]
    except ccxt.NetworkError as error:
        print(f"Fetch failed: {error}")
        return None
    else:
        return tick


def precise_amount(coin, amount):
    return float(broker.amount_to_precision(coin, amount))

def precise_price(coin, price):
    return float(broker.price_to_precision(coin, price))


if __name__ == "__main__":
    account = Account(20000,"BTC/USD")
    account.buy(0.001)
    print(round(0.0012,2))
    print(broker.amount_to_precision("BTC/USD",0.0012))
