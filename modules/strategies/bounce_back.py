COIN = "BTC/USD"
STOP_PCT = 0.02          # stop loss distance below the signal candle's low
RR = 0.55                # take profit as a multiple of risk
WICK_RATIO = 0.2         # body must be smaller than the lower wick * this
FEE = 0.001              # round-trip fee as a fraction of price
MAX_SLIPPAGE = 0.001     # skip if price has run this far above the signal close

last_signal_time = None  # remembers which candle we've already acted on


def bounce_back(candles, current_price, round_price=lambda p: p):
    """
    Checks the last COMPLETED candle for the pattern.
    Returns {"stop_loss", "take_profit"} or None.
    current_price: your expected fill price (e.g. latest ticker price)
    round_price: pass exchange.price_to_precision (wrapped in float) if using ccxt
    """
    global last_signal_time

    # Last row is the forming candle, so use the one before it
    candle = candles.iloc[-2]
    signal_time = candles.index[-2]

    # Already handled this candle
    if signal_time == last_signal_time:
        return None

    open_ = candle["open"]
    low = candle["low"]
    close = candle["close"]

    body = abs(close - open_)
    lower_wick = min(open_, close) - low

    if not body < lower_wick * WICK_RATIO:
        return None

    # Signal found: mark it used so it can't fire again, even if we skip it below
    last_signal_time = signal_time

    # Price already ran away from the signal close, so the setup is stale
    if current_price > close * (1 + MAX_SLIPPAGE):
        return None

    stop_loss = low * (1 - STOP_PCT)
    risk = current_price - stop_loss      # based on the real entry, not the old close
    if risk <= 0:
        return None

    take_profit = current_price + risk * RR

    # Reward must at least cover fees, otherwise the trade can't win
    if risk * RR <= current_price * FEE:
        return None

    # Buy
    return {
        "stop_loss": round_price(stop_loss),
        "take_profit": round_price(take_profit),
    }