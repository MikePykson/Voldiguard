"""Single application runner replacing the duplicated main0.py/main1.py loops."""
import datetime as dt
import threading
import ccxt

from voldiguard.trading.stop_monitor import run_monitor
from voldiguard.config import TIME_FORMAT
from voldiguard.trading.account import Account
from voldiguard.data.market_data import closed_candles
import voldiguard.strategies as strategies
from voldiguard.app.cli import manual_input

COIN = "BTC/USD"
TIMEFRAME = "1m"
POLL_SECONDS = 10
# Preserve the different balances and terminal commands in the original scripts.
MODE_STARTING_CASH = {"both": 2533.85, "bounce": 2551.17}


def candle_time(candle):
    # ccxt timestamps are milliseconds since epoch, UTC
    return dt.datetime.fromtimestamp(candle[0] / 1000, tz=dt.timezone.utc).strftime(TIME_FORMAT)


def run(mode="both", trade_cash=None, coin=COIN, timeframe=TIMEFRAME, poll_seconds=POLL_SECONDS):
    if mode not in MODE_STARTING_CASH:
        raise ValueError(f"Unknown runner mode: {mode}")
    if trade_cash is None:
        trade_cash = MODE_STARTING_CASH[mode]
    enabled_strategies = (strategies.bounce_back, strategies.breakout_signal) if mode == "both" else (strategies.bounce_back,)
    heading = "Bounce back and Breakout strategy" if mode == "both" else "Bounce back strategy"
    print(f"--------------------------------\n{heading}\n--------------------------------")
    account = Account(trade_cash, coin)
    starting_cash = account.cash

    # Only react to candles that close after startup
    last_seen = closed_candles(coin, timeframe, 2)[-1][0]

    stop_event = threading.Event()
    monitor = threading.Thread(target=run_monitor, args=(account, stop_event), daemon=True)
    input_monitor = threading.Thread(target=manual_input, args=(account, stop_event, mode == "bounce"), daemon=True)
    input_monitor.start()
    monitor.start()

    try:
        while not stop_event.is_set():
            if not monitor.is_alive():
                print("Monitor thread stopped, shutting down")
                break

            try:
                candles = closed_candles(coin, timeframe, 2)
            except ccxt.NetworkError as error:
                print(f"Fetch failed: {error}")
            else:
                newest = candles[-1]
                if newest[0] != last_seen:
                    last_seen = newest[0]
                    print(f"New candle {candle_time(newest)} close {newest[4]}")

                    if len(account.positions) < 5:
                        for strategy in enabled_strategies:
                            signal = strategy(candles)
                            if signal:
                                trade_id = account.buy_cash(account.cash * 0.2, signal["stop_loss"], signal["take_profit"])
                                if trade_id is not None:
                                    print(f"Opened trade {trade_id}: {signal}")

            stop_event.wait(poll_seconds)
    except KeyboardInterrupt:
        pass
    except EOFError:
        pass
    finally:
        stop_event.set()
        monitor.join()
        account.shutdown()
        print(f"Starting cash was: {starting_cash}")
        print(f"Ending cash was: {round(account.cash,2)}")
