import ccxt

exchange = ccxt.kraken()
exchange.load_markets()


def current_market_value(coin, broker):
    try:
        tick = broker.fetch_ticker(coin)["last"]
    except ccxt.NetworkError as error:
        print(f"Fetch failed: {error}")
        return None
    else:
        return tick


def precise_amount(coin, amount, broker):
    return float(broker.amount_to_precision(coin, amount))

def precise_price(coin, price, broker):
    return float(broker.price_to_precision(coin, price))
