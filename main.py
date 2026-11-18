import datetime as dt
import threading
import ccxt
from modules.stop_monitor import run_monitor
from modules.settings import TIME_FORMAT
from modules.paper_account import Account
from modules.market_data import closed_candles
import modules.strategies as strategies
from modules.money import portfolio_value
from modules.paper_account import current_market_value

COIN = "BTC/USD"
TIMEFRAME = "1m"
TRADE_CASH = 2533.85
POLL_SECONDS = 10

def manual_input():
    while True:
        i = input().strip().lower()
        if i in ("end", "stop", "exit"):
            stop_event.set()
            break
        elif i == "portfolio":
            print(f"Current Cash: {round(account.cash,2)}\n"
                  f"Current portfolio Value: {round(
                      portfolio_value(account.cash,account.positions,current_market_value(account.coin)),2
                  )}\n"
                  "Open positions:")
            for key, position in account.positions.items():
                print("----------------------------------")
                print(f"Position: {key}")
                for name, value in position.items():
                    print(f"  {name}: {value}")
                print("----------------------------------")

def candle_time(candle):
    # ccxt timestamps are milliseconds since epoch, UTC
    return dt.datetime.fromtimestamp(candle[0] / 1000, tz=dt.timezone.utc).strftime(TIME_FORMAT)

if __name__ == "__main__":
    print(f"--------------------------------\n"
          f"Bounce back and Breakout strategy\n"
          f"--------------------------------")
    account = Account(TRADE_CASH, COIN)
    starting_cash = account.cash

    # Only react to candles that close after startup
    last_seen = closed_candles(COIN, TIMEFRAME, 2)[-1][0]

    stop_event = threading.Event()
    monitor = threading.Thread(target=run_monitor, args=(account, stop_event), daemon=True)
    input_monitor = threading.Thread(target=manual_input, daemon=True)
    input_monitor.start()
    monitor.start()

    try:
        while not stop_event.is_set():
            if not monitor.is_alive():
                print("Monitor thread stopped, shutting down")
                break

            try:
                candles = closed_candles(COIN, TIMEFRAME, 2)
            except ccxt.NetworkError as error:
                print(f"Fetch failed: {error}")
            else:
                newest = candles[-1]
                if newest[0] != last_seen:
                    last_seen = newest[0]
                    print(f"New candle {candle_time(newest)} close {newest[4]}")

                    if len(account.positions) <= 5:
                        signal_a = strategies.bounce_back(candles)
                        signal_b = strategies.breakout_signal(candles)

                        if signal_a:
                            trade_id = account.buy_cash(account.cash*0.2, signal_a["stop_loss"], signal_a["take_profit"])
                            if trade_id is not None:
                                print(f"Opened trade {trade_id}: {signal_a}")

                        if signal_b:
                            trade_id = account.buy_cash(account.cash * 0.2, signal_b["stop_loss"], signal_b["take_profit"])
                            if trade_id is not None:
                                print(f"Opened trade {trade_id}: {signal_b}")


            stop_event.wait(POLL_SECONDS)
    except KeyboardInterrupt:
        pass
    except EOFError:
        pass
    finally:
        stop_event.set()
        input_monitor.join()
        monitor.join()
        account.shutdown()
        print(f"Starting cash was: {starting_cash}")
        print(f"Ending cash was: {round(account.cash,2)}")