REWARD_RATIO = 2  # take profit is this many times the distance from entry to stop

def breakout_signal(candles, reward_ratio=REWARD_RATIO):
    """Look at closed candles only: [timestamp, open, high, low, close, volume].

    Returns None (do nothing) or a dict with the stop loss and take profit to buy with.
    """
    if len(candles) < 2:
        return None

    previous = candles[-2]
    latest = candles[-1]

    prev_high, prev_low = previous[2], previous[3]
    close = latest[4]

    # Breakout: the latest candle closed above the previous candle's high
    if close <= prev_high:
        return None

    stop_loss = prev_low
    risk = close - stop_loss
    take_profit = close + risk * reward_ratio

    return {"stop_loss": stop_loss, "take_profit": take_profit}