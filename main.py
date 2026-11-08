import threading
from modules.account_monitor import run_monitor
from modules.trade import Account
from modules.trade import current_market_value

if __name__ == "__main__":
    account = Account(10000000,"BTC/USD")

    stop_event = threading.Event()

    # Start the monitor in a background thread
    monitor = threading.Thread(
        target=run_monitor,
        args=(account, stop_event)
    )

    monitor.start()

    try:

        account.buy(1, current_market_value("BTC/USD") - 0.1)

        while True:
            if input():
                break
    finally:
        stop_event.set()
        monitor.join()