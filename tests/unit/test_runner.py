"""Structural smoke checks for the merged main0/main1 application runner."""
from unittest.mock import Mock

import pytest

from voldiguard.app import runner


@pytest.mark.parametrize("mode,expected_cash,expected_strategy_calls", [
    ("both", 2533.85, ["bounce", "breakout"]),
    ("bounce", 2551.17, ["bounce"]),
])
def test_runner_preserves_original_modes(monkeypatch, mode, expected_cash, expected_strategy_calls):
    calls = []
    created = []

    class FakeAccount:
        def __init__(self, cash, coin):
            self.cash = cash
            self.coin = coin
            self.positions = {}
            self.orders = []
            self.was_shut_down = False
            created.append(self)

        def buy_cash(self, cash, stop_loss=None, take_profit=None):
            self.orders.append((cash, stop_loss, take_profit))
            return len(self.orders)

        def shutdown(self):
            self.was_shut_down = True

    class FakeEvent:
        def __init__(self):
            self.done = False

        def set(self):
            self.done = True

        def is_set(self):
            return self.done

        def wait(self, seconds):
            self.done = True

    class FakeThread:
        def __init__(self, target, args, daemon):
            self.target = target
            self.args = args

        def start(self):
            pass  # Don't start background Kraken calls or interactive stdin.

        def is_alive(self):
            return True

        def join(self):
            pass

    candles = [
        [[1704067200000, 100, 110, 90, 100, 1]],
        [[1704067200000, 100, 110, 90, 100, 1],
         [1704067260000, 100, 110, 90, 105, 1]],
    ]
    monkeypatch.setattr(runner, "Account", FakeAccount)
    monkeypatch.setattr(runner.threading, "Event", FakeEvent)
    monkeypatch.setattr(runner.threading, "Thread", FakeThread)
    monkeypatch.setattr(runner, "closed_candles", lambda *args: candles.pop(0))
    monkeypatch.setattr(runner.strategies, "bounce_back", lambda data: calls.append("bounce") or {"stop_loss": 90, "take_profit": 120})
    monkeypatch.setattr(runner.strategies, "breakout_signal", lambda data: calls.append("breakout") or {"stop_loss": 95, "take_profit": 125})

    runner.run(mode=mode, poll_seconds=0.01)

    assert calls == expected_strategy_calls
    assert created[0].cash == pytest.approx(expected_cash)
    assert created[0].was_shut_down is True
    assert len(created[0].orders) == len(expected_strategy_calls)


def test_runner_rejects_unknown_mode_without_starting_account(monkeypatch):
    monkeypatch.setattr(runner, "Account", Mock(side_effect=AssertionError("not needed")))
    with pytest.raises(ValueError, match="Unknown runner mode"):
        runner.run(mode="invalid")
