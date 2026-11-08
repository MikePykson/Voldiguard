import datetime as dt
import threading
import ccxt
from modules.stop_monitor import run_monitor
from modules.settings import TIME_FORMAT
from modules.paper_account import Account
from modules.market_data import closed_candles
import modules.strategies as strategys

COIN = "BTC/USD"
TIMEFRAME = "1m"
TRADE_CASH = 70000
POLL_SECONDS = 10

def end_task():
    while True:
        i = input().strip().lower()
        if i in ("end", "stop", "exit"):
            stop_event.set()
            break

def candle_time(candle):
    # ccxt timestamps are milliseconds since epoch, UTC
    return dt.datetime.fromtimestamp(candle[0] / 1000, tz=dt.timezone.utc).strftime(TIME_FORMAT)

if __name__ == "__main__":
    account = Account(80000, COIN)
    starting_cash = account.cash

    # Only react to candles that close after startup
    last_seen = closed_candles(COIN, TIMEFRAME, 2)[-1][0]

    stop_event = threading.Event()
    monitor = threading.Thread(target=run_monitor, args=(account, stop_event), daemon=True)
    input_monitor = threading.Thread(target=end_task, daemon=True)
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

                    if len(account.positions) == 0:
                        signal = strategys._01.breakout_signal(candles)
                        if signal:
                            trade_id = account.buy_cash(TRADE_CASH, signal["stop_loss"], signal["take_profit"])
                            if trade_id is not None:
                                print(f"Opened trade {trade_id}: {signal}")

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