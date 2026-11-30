"""Terminal interactions. Trading decisions are orchestrated by runner.py."""
import argparse
from voldiguard.validation import validate_number
from voldiguard.data.market_data import ohlcv_data, VALID_SYMBOLS, VALID_TIMEFRAMES
from voldiguard.trading.money import portfolio_value
from voldiguard.trading.account import current_market_value

def repeat_ohlcv_data():
    while True:
        c = input("Enter Coin: ")
        if c in VALID_SYMBOLS:
            break
    while True:
        t = input("Enter Timeframe: ")
        if t in VALID_TIMEFRAMES:
            break
    while True:
        try:
            x,l = validate_number(int(input("Enter Limit: ")))
            if x:
                break
        except ValueError:
            pass
    return ohlcv_data(c,t,int(l))


def manual_input(account, stop_event, extended_commands=False):
    """Handle the manual commands originally duplicated in main0/main1."""
    commands = ("end", "stop", "exit", "close", "return", "cancel") if extended_commands else ("end", "stop", "exit")
    while True:
        i = input().strip().lower()
        if i in commands:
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


def main():
    parser = argparse.ArgumentParser(description="Voldiguard paper-trading CLI")
    parser.add_argument("--mode", choices=("both", "bounce"), default="both",
                        help="Run both strategies, or bounce-back only")
    parser.add_argument("--cash", type=float, default=None,
                        help="Override the original mode-specific starting balance")
    options = parser.parse_args()
    from voldiguard.app.runner import run
    run(mode=options.mode, trade_cash=options.cash)


if __name__ == "__main__":
    main()
