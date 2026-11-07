import asyncio
import ccxt.async_support as ccxt
import modules.trade as trade

def check_exit(position, price):
    stop_loss = position["stop_loss"]
    take_profit = position["take_profit"]
    position_type = position["type"]

    if position_type == "buy":
        if stop_loss is not None and price <= stop_loss:
            return "stop_loss"
        if take_profit is not None and price >= take_profit:
            return "take_profit"
    elif position_type == "sell":
        if stop_loss is not None and price >= stop_loss:
            return "stop_loss"
        if take_profit is not None and price <= take_profit:
            return "take_profit"
    else:
        raise ValueError(f"Unknown position type: {position_type}")

    return None

async def account_check(account, stop_event):
    if not isinstance(account,trade.Account):
        raise trade.TradeError("smth smth")
    exchange = ccxt.kraken({
        "enableRateLimit": True
    })

    try:
        while not stop_event.is_set():
            ticker = await exchange.fetch_ticker(account.coin)
            price = ticker["last"]

            positions = account.positions

            for a in positions:
                c = check_exit(positions[a],price)
                if c is not None:
                    print(c)

            await asyncio.sleep(1)
    finally:
        await exchange.close()


def run_monitor(account, stop_event):
    asyncio.run(account_check(account, stop_event))
