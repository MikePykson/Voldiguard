import asyncio
import ccxt.async_support as ccxt
import modules.trade as trade
import modules.calculation as calc

def check_exit(position, price,account):
    value,_ = calc.validate_number(price)
    if not value:
        print(_)
        return None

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
        print(f"Unknown position type {position_type}: Adding position to flagged")
        account.flagged.update(position)
        return None

    return None


async def account_check(account, stop_event):
    exchange = ccxt.kraken({
        "enableRateLimit": True
    })

    try:
        while not stop_event.is_set():
            try:
                ticker = await exchange.fetch_ticker(account.coin)
                price = ticker["last"]
            except ccxt.NetworkError:
                print("Skipping tick: Invalid fetch")
                continue

            positions = dict(account.positions.items())

            for trade_id in positions:
                reason = check_exit(positions[trade_id], price,account)
                if reason is not None:
                    account.exit(trade_id)

            await asyncio.sleep(1)
    finally:
        await exchange.close()


def run_monitor(account, stop_event):
    if not isinstance(account, trade.Account):
        raise trade.TradeError(f"Account was not of type class Account")
    asyncio.run(account_check(account, stop_event))
