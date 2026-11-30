"""Tests for voldiguard.strategies.breakout.breakout_signal.

OHLCV candle layout: [timestamp_ms, open, high, low, close, volume].
These tests use invented candles (no Kraken or network calls).
"""

from copy import deepcopy

import pytest

from voldiguard.strategies.breakout import breakout_signal


def candle(open_, high, low, close, *, timestamp=1_700_000_000_000, volume=1):
    """Build one six-value CCXT-style OHLCV candle."""
    return [timestamp, open_, high, low, close, volume]


def breaking_candles():
    previous = candle(100, 110, 90, 100)
    latest = candle(105, 117, 104, 115, timestamp=1_700_000_060_000)
    return [previous, latest]


@pytest.mark.parametrize("candles", [[], [candle(100, 110, 90, 100)]])
def test_insufficient_candles_return_none(candles):
    assert breakout_signal(candles) is None


@pytest.mark.parametrize("closing_price", [109, 110])
def test_requires_close_strictly_above_previous_high(closing_price):
    candles = [
        candle(100, 110, 90, 100),
        candle(105, 120, 100, closing_price),
    ]
    assert breakout_signal(candles) is None


def test_breakout_uses_previous_low_as_stop_and_risk_based_target():
    signal = breakout_signal(breaking_candles())
    assert isinstance(signal, dict)
    assert set(signal) == {"stop_loss", "take_profit"}
    assert signal["stop_loss"] == pytest.approx(90)
    # Entry=115, stop=90, risk=25, default reward ratio=2.
    assert signal["take_profit"] == pytest.approx(165)


@pytest.mark.parametrize(
    "reward_ratio, expected_target",
    [
        (0.5, 127.5),
        (1, 140),
        (2, 165),
        (3, 190),
    ],
)
def test_custom_reward_ratio_sets_take_profit(reward_ratio, expected_target):
    signal = breakout_signal(breaking_candles(), reward_ratio=reward_ratio)
    assert signal is not None
    assert signal["stop_loss"] == pytest.approx(90)
    assert signal["take_profit"] == pytest.approx(expected_target)


def test_crossing_previous_high_with_only_a_wick_is_not_a_breakout():
    candles = [
        candle(100, 110, 90, 100),
        candle(105, 120, 100, 109),
    ]
    assert breakout_signal(candles) is None


def test_older_history_does_not_change_a_signal():
    candles = breaking_candles()
    old = candle(400, 500, 350, 400, timestamp=1_699_999_940_000)
    assert breakout_signal([old, *candles]) == breakout_signal(candles)


def test_uses_last_two_candles_not_first_two():
    no_breakout = [
        candle(100, 110, 90, 100),
        candle(100, 115, 95, 105),
    ]
    assert breakout_signal(no_breakout) is None
    assert breakout_signal([*no_breakout, *breaking_candles()]) is not None


def test_does_not_change_input_candles():
    candles = breaking_candles()
    before = deepcopy(candles)
    breakout_signal(candles)
    assert candles == before


@pytest.mark.parametrize(
    "previous_high, previous_low, entry_price, reward_ratio",
    [
        (110, 90, 115, 0.5),
        (110, 90, 115, 2),
        (90, 70, 95, 3),
        (500, 475, 505, 1),
    ],
)
def test_long_signal_has_positive_risk_and_reward(
    previous_high, previous_low, entry_price, reward_ratio
):
    candles = [
        candle(previous_low, previous_high, previous_low, previous_low),
        candle(entry_price, entry_price + 1, entry_price - 1, entry_price),
    ]
    signal = breakout_signal(candles, reward_ratio=reward_ratio)
    assert signal is not None
    assert signal["stop_loss"] < entry_price < signal["take_profit"]
    risk = entry_price - signal["stop_loss"]
    reward = signal["take_profit"] - entry_price
    assert reward / risk == pytest.approx(reward_ratio)


# Proposed contract: strategy settings must not create invalid trade levels.
# These tests intentionally FAIL on the archived strategy until it validates
# reward_ratio. If you prefer another error policy, update this contract first.
@pytest.mark.parametrize("bad_ratio", [0, -1, float("nan"), float("inf")])
def test_rejects_nonpositive_or_nonfinite_reward_ratio(bad_ratio):
    with pytest.raises(ValueError):
        breakout_signal(breaking_candles(), reward_ratio=bad_ratio)


def test_rejects_non_numeric_reward_ratio():
    with pytest.raises(ValueError):
        breakout_signal(breaking_candles(), reward_ratio="oops")
