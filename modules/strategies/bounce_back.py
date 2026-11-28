COIN = "BTC/USD"
STOP_PCT = 0.02      # stop loss distance below the signal candle's low
RR = 0.55             # take profit as a multiple of risk
WICK_RATIO = 0.2     # body must be smaller than the lower wick * this
FEE = 0.001          # round-trip fee as a fraction of price (adjust for your exchange)

def bounce_back(candles):
    if not 6 > len(candles) > 0:
        return None
    candle = candles[-1]
    open_ = candle[1]
    low = candle[3]
    close = candle[4]

    body = abs(close - open_)
    lower_wick = min(open_, close) - low

    if body < lower_wick * WICK_RATIO:
        stop_loss = low * (1 - STOP_PCT)
        risk = close - stop_loss
        take_profit = close + risk * RR

        # Buy
        return {"stop_loss": stop_loss, "take_profit": take_profit}
    return None

