import ccxt
import calculation
import datetime as dt
import config
import market_monitor
import asyncio
import market_data

broker = ccxt.kraken()

class TradeError(Exception):
    pass

class Account:
    def __init__(self,cash,coin):
        broker.load_markets()
        calculation.require_number(cash,False)

        if coin not in broker.symbols:
            raise TradeError(f"Invalid coin {coin}")

        self.coin = coin
        self.positions = []
        self.cash = cash

    def _open_position(self, amount, side, stop_loss=None, take_profit=None):

        valid, _ = calculation.validate_number(amount)

        if not valid or amount <= 0:
            print(f"Invalid amount: {amount}")
            return

        for name, value in {
            "Stop loss": stop_loss,
            "Take profit": take_profit
        }.items():

            if value is not None:
                valid, _ = calculation.validate_number(value)

                if not valid or value <= 0:
                    print(f"Invalid {name}: {value}")
                    return

        current = current_market_value(self.coin)
        timestamp = dt.datetime.now().strftime(config.TIME_FORMAT)

        cost = amount * current

        if cost > self.cash:
            print(f"Insufficient cash: {cost} > {self.cash}")
            return

        position = {
            hash((timestamp,len(self.positions)+1)): {
                "timestamp": timestamp,
                "amount": amount,
                "type": side,
                "entry_price": current,
                "stop_loss": stop_loss,
                "take_profit": take_profit
            }
        }

        self.positions.append(position)
        self.cash -= cost

        return timestamp

    def buy(self, amount=0.0, stop_loss=None, take_profit=None):
        return self._open_position(amount, "buy", stop_loss, take_profit)

    def sell(self, amount=0.0, stop_loss=None, take_profit=None):
        return self._open_position(amount, "sell", stop_loss, take_profit)

    def exit(self, position):
        for trade in self.positions:
            if position in trade:
                amount = trade[position]["amount"]
                current = current_market_value(self.coin)

                self.cash += amount * current
                self.positions.remove(trade)
                return True

        print(f"Position not found: {position}")
        return False
    def shutdown(self):
        pass

def current_market_value(coin):
    ticker = broker.fetch_ticker("BTC/USD")
    return ticker["last"]

if __name__ == "__main__":
    account = Account(80000,"BTC/USD")
    print(account.cash)
    position_a = account.sell(1)
    print(len(account.positions))

    if input():
        account.exit(position_a)
    print(account.positions)
    print(account.cash)