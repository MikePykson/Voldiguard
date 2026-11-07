import ccxt
import modules.calculation as calculation
import datetime as dt
import modules.config as config
import itertools
import threading

broker = ccxt.kraken()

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
        self.flagged = {}

    def _open_position(self, amount, side, stop_loss=None, take_profit=None):
        valid, _ = calculation.validate_number(amount)
        if not valid:
            print(f"Invalid amount: {amount}")
            return None

        for name, value in {"Stop loss": stop_loss, "Take profit": take_profit}.items():
            if value is not None:
                valid, _ = calculation.validate_number(value)
                if not valid:
                    print(f"Invalid {name}: {value}")
                    return None

        current = current_market_value(self.coin)
        timestamp = dt.datetime.now(dt.timezone.utc).strftime(config.TIME_FORMAT)
        cost = amount * current

        with self._lock:
            if cost > self.cash:
                print(f"Insufficient cash: {cost} > {self.cash}")
                return None

            trade_id = next(self._ids)
            self.positions[trade_id] = {
                "timestamp": timestamp,
                "amount": amount,
                "type": side,
                "entry_price": current,
                "stop_loss": stop_loss,
                "take_profit": take_profit,
            }
            self.cash -= cost

        return trade_id

    def buy(self, amount=0.0, stop_loss=None, take_profit=None):
        return self._open_position(amount, "buy", stop_loss, take_profit)

    def sell(self, amount=0.0, stop_loss=None, take_profit=None):
        return self._open_position(amount, "sell", stop_loss, take_profit)

    def exit(self, trade_id, price=None):
        if price is None:
            price = current_market_value(self.coin)

        with self._lock:
            try:
                data = self.positions.pop(trade_id)
            except IndexError:
                print(f"Position not found: {trade_id}")
                return False

            self.cash += data["amount"] * price
            return True

    def shutdown(self):
        pass


def current_market_value(coin):
    ticker = broker.fetch_ticker("BTC/USD")
    return ticker["last"]

if __name__ == "__main__":
    account = Account(80000,"BTC/USD")
    position_a = account.sell(1)
    account.exit(position_a)
