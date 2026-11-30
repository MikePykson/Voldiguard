from voldiguard.validation import *

REWARD_RATIO = 2  # take profit is this many times the distance from entry to stop

def breakout_signal(candles, reward_ratio=REWARD_RATIO):
    valid, value = validate_number(reward_ratio)
    if not valid:
        raise ValueError
    reward_ratio = value

    if len(candles) < 2:
        return None

    previous = candles[-2]
    latest = candles[-1]

    prev_high, prev_low = previous[2], previous[3]
    close = latest[4]

    if close <= prev_high:
        return None

    stop_loss = prev_low
    risk = close - stop_loss
    take_profit = close + risk * reward_ratio

    return {"stop_loss": stop_loss, "take_profit": take_profit}