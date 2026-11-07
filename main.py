import threading
from modules.account_monitor import run_monitor

class Account:
    def __init__(self):
        self.coin = "BTC/USD"
        self.positions = [
            {
                "2026-11-06T00:35:35Z": {
                    "amount": 0.01,
                    "type": "buy"
                }
            }
        ]


if __name__ == "__main__":
    account = Account()

    stop_event = threading.Event()

    # Start the monitor in a background thread
    monitor = threading.Thread(
        target=run_monitor,
        args=(account, stop_event)
    )

    monitor.start()

    try:
        # Rest of the code
        pass
    finally:
        stop_event.set()
        monitor.join()