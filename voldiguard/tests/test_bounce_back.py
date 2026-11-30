"""Tests for voldiguard.strategies.bounce_back.bounce_back.

OHLCV candle layout: [timestamp_ms, open, high, low, close, volume].
These tests use invented candles (no Kraken or network calls).
"""

from copy import deepcopy
from importlib import import_module

import pytest

# The strategies package also exports a function called `bounce_back`.
# import_module gets the module itself, so we can patch its constants.
bounce_module = import_module("voldiguard.strategies.bounce_back")


def candle(open_, high, low, close, *, timestamp=1_700_000_000_000, volume=1):
    """Build one six-value CCXT-style OHLCV candle."""
    return [timestamp, open_, high, low, close, volume]


def long_lower_wick():
    # body=2; lower wick=min(100, 102)-80=20; 2 < 20*0.2.
    return candle(100, 105, 80, 102)


def assert_levels(signal, *, entry, low, stop_pct=0.02, rr=0.55):
    assert isinstance(signal, dict)
    assert set(signal) == {"stop_loss", "take_profit"}
    expected_stop = low * (1 - stop_pct)
    expected_risk = entry - expected_stop
    assert signal["stop_loss"] == pytest.approx(expected_stop)
    assert signal["take_profit"] == pytest.approx(entry + expected_risk * rr)


def test_long_lower_wick_generates_levels():
    signal = bounce_module.bounce_back([long_lower_wick()])
    assert_levels(signal, entry=102, low=80)


@pytest.mark.parametrize(
    "open_, high, low, close",
    [
        (100, 110, 80, 108),  # body=8, lower wick=20, threshold=4
        (100, 104, 80, 104),  # body=4 equals threshold=4: strict < fails
        (100, 110, 100, 103),  # no lower wick
        (100, 100, 100, 100),  # zero body, zero lower wick
    ],
)
def test_no_signal_without_a_sufficient_lower_wick(open_, high, low, close):
    assert bounce_module.bounce_back([candle(open_, high, low, close)]) is None


@pytest.mark.parametrize(
    "open_, high, low, close",
    [
        (100, 105, 80, 102),   # bullish candle
        (102, 105, 80, 100),   # bearish candle: also allowed by current rule
        (100, 105, 80, 100),   # doji with a lower wick
    ],
)
def test_rule_works_for_bullish_bearish_and_doji_candles(open_, high, low, close):
    signal = bounce_module.bounce_back([candle(open_, high, low, close)])
    assert_levels(signal, entry=close, low=low)


def test_uses_only_latest_candle_when_deciding():
    earlier = long_lower_wick()
    latest_no_signal = candle(100, 110, 90, 108, timestamp=1_700_000_060_000)
    assert bounce_module.bounce_back([earlier, latest_no_signal]) is None
    assert bounce_module.bounce_back([latest_no_signal, earlier]) is not None


def test_historical_candles_do_not_change_latest_signal():
    latest = long_lower_wick()
    older = candle(100, 120, 99, 110, timestamp=1_699_999_940_000)
    assert bounce_module.bounce_back([older, latest]) == bounce_module.bounce_back([latest])


def test_input_candles_are_not_modified():
    candles = [long_lower_wick()]
    before = deepcopy(candles)
    bounce_module.bounce_back(candles)
    assert candles == before


def test_configured_stop_distance_controls_stop_price(monkeypatch):
    monkeypatch.setattr(bounce_module, "STOP_PCT", 0.05)
    signal = bounce_module.bounce_back([long_lower_wick()])
    assert_levels(signal, entry=102, low=80, stop_pct=0.05)


def test_configured_reward_ratio_controls_take_profit(monkeypatch):
    monkeypatch.setattr(bounce_module, "RR", 2.0)
    signal = bounce_module.bounce_back([long_lower_wick()])
    assert_levels(signal, entry=102, low=80, rr=2.0)


def test_configured_wick_ratio_controls_signal_threshold(monkeypatch):
    # body=3, lower wick=20. At ratio=0.2, threshold=4: signal.
    selected = candle(100, 105, 80, 103)
    assert bounce_module.bounce_back([selected]) is not None
    # At ratio=0.1, threshold=2: no signal.
    monkeypatch.setattr(bounce_module, "WICK_RATIO", 0.1)
    assert bounce_module.bounce_back([selected]) is None


@pytest.mark.parametrize(
    "open_, high, low, close",
    [
        (100, 105, 80, 102),
        (102, 105, 80, 100),
        (100, 105, 80, 100),
    ],
)
def test_signal_has_stop_below_entry_and_target_above_entry(open_, high, low, close):
    signal = bounce_module.bounce_back([candle(open_, high, low, close)])
    assert signal is not None
    assert signal["stop_loss"] < close < signal["take_profit"]


# Proposed robustness improvement: mirror breakout_signal([]) -> None.
# This test intentionally FAILS on the archived strategy: it indexes [-1].
def test_no_candles_return_none():
    assert bounce_module.bounce_back([]) is None
