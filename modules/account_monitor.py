import asyncio
import ccxt.async_support as ccxt

async def account_check(account, stop_event):
    exchange = ccxt.kraken({
        "enableRateLimit": True
    })

    try:
        while not stop_event.is_set():
            ticker = await exchange.fetch_ticker(account.coin)
            price = ticker["last"]

            if price is not None:
                print(f"Market price: ${price}")

                for position in account.positions:
                    for timestamp, data in position.items():
                        stop_loss = data["stop_loss"]
                        value = data["amount"] * price
                        type = data["type"]

                        if stop_loss is not None:
                            if type == "sell":
                                if value <= stop_loss:
                                    account.exit(timestamp)
                            if type == "buy":
                                if value >= stop_loss:
                                    account.exit(timestamp)


            await asyncio.sleep(2)

    finally:
        await exchange.close()


def run_monitor(account, stop_event):
    asyncio.run(account_check(account, stop_event))