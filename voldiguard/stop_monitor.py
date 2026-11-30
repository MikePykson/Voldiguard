import asyncio
import ccxt.async_support as ccxt
import voldiguard.validation as calc

def check_exit(position, price):
    stop_loss = position["stop_loss"]
    take_profit = position["take_profit"]
    position_type = position["type"]

    if position_type == "buy":
        if stop_loss is not None and price <= stop_loss:
            return "stop_loss"
        if take_profit is not None and price >= take_profit:
            return "take_profit"

    else:
        raise ValueError(f"Unknown position type: {position_type}")
    return None

def check_positions(account, price):
    value,secondary = calc.validate_number(price)
    if not value:
        print(secondary)
        return
    price = secondary

    for trade_id, data in list(account.positions.items()):
        try:
            reason = check_exit(data, price)
        except ValueError as error:
            print(f"Skipping position {trade_id}: {error}")
            continue
        except KeyError as error:
            print(f"Missing key {error}")
            continue

        if reason:
            if account.exit(trade_id, price):
                print(f"Closed {trade_id} at {price} ({reason})")

async def account_check(account, stop_event,interval=1):
    exchange = ccxt.kraken({"enableRateLimit": True})

    try:
        while not stop_event.is_set():
            try:
                ticker = await exchange.fetch_ticker(account.coin)
                price = ticker["last"]

            except ccxt.NetworkError as error:
                print(f"Fetch failed: {error}")
            else:
                check_positions(account, price)

            await asyncio.to_thread(stop_event.wait,interval)
    finally:
        await exchange.close()

def run_monitor(account, stop_event):
    asyncio.run(account_check(account, stop_event))
