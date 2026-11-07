import threading
from modules.account_monitor import run_monitor
from modules.trade import Account

if __name__ == "__main__":
    account = Account(80000,"BTC/USD")
    account.buy(0.1)

    stop_event = threading.Event()

    # Start the monitor in a background thread
    monitor = threading.Thread(
        target=run_monitor,
        args=(account, stop_event)
    )

    monitor.start()

    try:
        while True:
            if input():
                break
    finally:
        stop_event.set()
        monitor.join()