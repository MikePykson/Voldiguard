from modules import validation as calculation,money,settings as config
import ccxt
from modules.exchange import exchange as broker
import datetime as dt
import itertools
import threading

class TradeError(Exception):
    pass

def precise(coin,amount):
    new = calculation.require_number(broker.amount_to_precision(coin, amount))
    return float(new)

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

        self.maker_fee = broker["maker"]
        self.taker_fee = broker["taker"]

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

            trade_id = next(self._ids)
            self.positions[trade_id] = {
                "timestamp": timestamp,
                "amount": amount,
                "type": side,
                "entry_price": price,
                "stop_loss": stop_loss,
                "take_profit": take_profit,
            }
            self.cash -= cost

            print(f"----------------------------------\n"
                  f"Position opened at: {timestamp}\n"
                  f"Price: {precise(self.coin,price)}\n"
                  f"Amount: {precise(self.coin,amount)}\n"
                  f"Stop Loss: {precise(self.coin,stop_loss) if stop_loss is not None else "N/A"}\n"
                  f"Take Profit: {precise(self.coin,take_profit) if take_profit is not None else "N/A"}\n"
                  f"----------------------------------")

        return trade_id

    def buy_cash(self, cash=0.0,stop_loss=None,take_profit=None):
        value,error = calculation.validate_number(cash)
        if not value:
            print(error)
            return None

        if cash <= self.cash:
            price = current_market_value(self.coin)
            if price is None:
                return None
            amount = float(broker.amount_to_precision(self.coin, cash/price))

            return self._open_position(amount,"buy",stop_loss,take_profit,price)
        else:
            print(f"Cash trade: {cash} Was more than holding cash: {self.cash}")
            return None

    def buy(self, amount=0.0, stop_loss=None, take_profit=None):
        return self._open_position(amount, "buy", stop_loss, take_profit)

    def exit(self, trade_id, price=None):
        if price is None:
            while True:
                price = current_market_value(self.coin)
                if price is not None:
                    break

        with self._lock:
            data = self.positions.pop(trade_id,None)
            if data is None:
                return False

            self.cash += data["amount"] * price
            return True

    def shutdown(self):
        for trade_id in list(self.positions):
            self.exit(trade_id)

    def trading_fee_rate(self, amount, price, order_type="taker"):
        market = broker.market(self.coin)

        if market.get("percentage") is not True:
            raise ValueError("Market does not confirm percentage-based fees")

        fee_rate = market.get(order_type)

        if fee_rate is None:
            raise ValueError("Fee rate unavailable")

        trade_value = amount * price
        fee = trade_value * fee_rate

        return fee

def current_market_value(coin):
    try:
        tick = broker.fetch_ticker(coin)["last"]
    except ccxt.NetworkError as error:
        print(f"Fetch failed: {error}")
        return None
    else:
        return tick

if __name__ == "__main__":
    account = Account(20000,"BTC/USD")
    account.buy(0.001)
    print(round(0.0012,2))
    print(broker.amount_to_precision("BTC/USD",0.0012))
    print(account.positions)

    broker.calculate_fee(account.coin,)
    print(money.trading_fee_rate(broker,account.symbol,))
