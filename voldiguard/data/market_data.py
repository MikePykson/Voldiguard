"""Fetch OHLCV market data; no terminal interaction or CSV writes."""
from voldiguard.validation import validate_number
from voldiguard.exchange import exchange

VALID_SYMBOLS = exchange.symbols
VALID_TIMEFRAMES = [i for i in exchange.timeframes]

class MarketError(Exception):
    def __init__(self, problems):
        self.problems = list(problems)
        super().__init__("\n".join(self.problems))

def ohlcv_data(coin,timeframe,limit,since=None):
    # Optional UTC timestamp (milliseconds). Existing 3-argument calls still work.
    if coin not in VALID_SYMBOLS:
        raise MarketError([f"Invalid symbol {coin}"])

    if timeframe not in VALID_TIMEFRAMES:
        raise MarketError([f"Invalid timeframe {timeframe}"])

    valid, reason = validate_number(limit)
    if not valid:
        raise MarketError([reason])
    elif not reason.is_integer():
        raise MarketError([f"{reason} was not of class integer"])
    limit = reason

    return exchange.fetch_ohlcv(coin,timeframe,limit=limit,since=since)

def closed_candles(coin, timeframe, limit):
    valid, secondary = validate_number(limit)
    if not valid:
        raise MarketError([f"Invalid limit {limit}"])
    limit = secondary

    return ohlcv_data(coin,timeframe,limit+1)[:-1]
