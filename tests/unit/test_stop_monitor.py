"""Unit and controlled g tests for voldiguard.stop_monitor.

No network requests are made: ccxt.async_support.kraken is replaced with a
small asynchronous fake. Tests that exercise the event loop use asyncio.run(),
so pytest-asyncio is not required.

The numeric-string-price test documents a desirable contract that may fail on
older versions: check_positions() validates a string but forgets to use the
converted float. See stop_monitor_testing_notes.md for the explanation.
"""

import asyncio
from copy import deepcopy

import pytest

from voldiguard.trading import stop_monitor


# ---------------------------------------------------------------------------
# Helpers: a simple account, exchange, and stop signal
# ---------------------------------------------------------------------------


def long_position(stop_loss=None, take_profit=None):
    """A complete long-position record for check_exit()."""
    return {
        "type": "buy",
        "stop_loss": stop_loss,
        "take_profit": take_profit,
    }


class FakeAccount:
    """Records exit calls without involving the full paper-trading account."""

    def __init__(self, positions=None, exit_success=True):
        self.coin = "BTC/USD"
        self.positions = deepcopy(positions) if positions is not None else {}
        self.exit_calls = []
        self.exit_success = exit_success

    def exit(self, trade_id, price):
        self.exit_calls.append((trade_id, price))
        if self.exit_success and trade_id in self.positions:
            self.positions.pop(trade_id)
            return True
        return False


class FakeAsyncExchange:
    """Provides fixed ticker responses and records whether close() was called."""

    def __init__(self, responses=None):
        self.responses = list(responses or [])
        self.fetch_symbols = []
        self.close_count = 0
        self.created_with = []

    async def fetch_ticker(self, symbol):
        self.fetch_symbols.append(symbol)
        if not self.responses:
            raise AssertionError("The fake exchange ran out of ticker responses")
        response = self.responses.pop(0)
        if isinstance(response, BaseException):
            raise response
        return response

    async def close(self):
        self.close_count += 1


class StopAfterWaits:
    """An event-like test object that stops after N polling intervals.

    Its wait() method returns immediately. account_check() calls that method
    through asyncio.to_thread(), so tests don't actually sleep.
    """

    def __init__(self, number_of_waits):
        self.number_of_waits = number_of_waits
        self.wait_calls = []
        self.stopped = False

    def is_set(self):
        return self.stopped

    def wait(self, interval):
        self.wait_calls.append(interval)
        if len(self.wait_calls) >= self.number_of_waits:
            self.stopped = True
        return self.stopped


@pytest.fixture
def fake_async_exchange(monkeypatch):
    """Replace the async CCXT exchange constructor only for this test."""
    exchange = FakeAsyncExchange()

    def create_exchange(config):
        exchange.created_with.append(config)
        return exchange

    monkeypatch.setattr(stop_monitor.ccxt, "kraken", create_exchange)
    return exchange


# ---------------------------------------------------------------------------
# 1. check_exit(): price-trigger rules (pure function)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("price, expected", [
    (89, "stop_loss"),
    (90, "stop_loss"),       # Exact boundary must trigger
    (90.01, None),
    (100, None),
    (109.99, None),
    (110, "take_profit"),   # Exact boundary must trigger
    (111, "take_profit"),
])
def test_check_exit_with_both_protection_prices(price, expected):
    assert stop_monitor.check_exit(long_position(90, 110), price) == expected


@pytest.mark.parametrize("position, price, expected", [
    (long_position(stop_loss=90), 89, "stop_loss"),
    (long_position(stop_loss=90), 100, None),
    (long_position(take_profit=110), 111, "take_profit"),
    (long_position(take_profit=110), 100, None),
    (long_position(), 1, None),
    (long_position(), 100_000, None),
])
def test_check_exit_with_optional_protection(position, price, expected):
    assert stop_monitor.check_exit(position, price) == expected


@pytest.mark.parametrize("position_type", ["sell", "short", "other", None, 123])
def test_check_exit_rejects_unsupported_position_types(position_type):
    position = {**long_position(90, 110), "type": position_type}
    with pytest.raises(ValueError, match="Unknown position type"):
        stop_monitor.check_exit(position, 100)


@pytest.mark.parametrize("missing_key", ["stop_loss", "take_profit", "type"])
def test_check_exit_missing_required_fields_raises(missing_key):
    position = long_position(90, 110)
    del position[missing_key]
    with pytest.raises(KeyError):
        stop_monitor.check_exit(position, 100)


def test_check_exit_does_not_change_position_data():
    position = long_position(90, 110)
    original = deepcopy(position)
    stop_monitor.check_exit(position, 90)
    assert position == original


# ---------------------------------------------------------------------------
# 2. check_positions(): scanning positions and requesting exits
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("price, expected_reason", [
    (89, "stop_loss"),
    (90, "stop_loss"),
    (110, "take_profit"),
    (111, "take_profit"),
])
def test_check_positions_closes_triggered_trade(price, expected_reason, capsys):
    account = FakeAccount({1: long_position(90, 110)})

    stop_monitor.check_positions(account, price)

    assert account.exit_calls == [(1, price)]
    assert account.positions == {}
    assert expected_reason in capsys.readouterr().out


@pytest.mark.parametrize("price", [91, 100, 109])
def test_check_positions_keeps_untriggered_trade_open(price):
    positions = {7: long_position(90, 110)}
    account = FakeAccount(positions)

    stop_monitor.check_positions(account, price)

    assert account.exit_calls == []
    assert account.positions == positions


def test_check_positions_closes_multiple_triggered_positions():
    account = FakeAccount({
        1: long_position(stop_loss=95),
        2: long_position(take_profit=85),
        3: long_position(stop_loss=50, take_profit=120),
    })

    stop_monitor.check_positions(account, 90)

    assert account.exit_calls == [(1, 90), (2, 90)]
    assert list(account.positions) == [3]


def test_check_positions_handles_empty_account():
    account = FakeAccount()
    assert stop_monitor.check_positions(account, 100) is None
    assert account.exit_calls == []


def test_check_positions_does_not_retry_already_closed_trade():
    account = FakeAccount({1: long_position(stop_loss=90)})
    stop_monitor.check_positions(account, 80)
    stop_monitor.check_positions(account, 80)
    assert account.exit_calls == [(1, 80)]


def test_check_positions_keeps_trade_if_exit_returns_false(capsys):
    account = FakeAccount({1: long_position(stop_loss=90)}, exit_success=False)
    stop_monitor.check_positions(account, 80)
    assert account.exit_calls == [(1, 80)]
    assert 1 in account.positions
    assert "Closed" not in capsys.readouterr().out


@pytest.mark.parametrize("bad_price", [
    "bad", None, True, False, 0, -1, float("nan"), float("inf"),
])
def test_check_positions_invalid_market_prices_do_not_trigger_exits(bad_price, capsys):
    positions = {1: long_position(stop_loss=90, take_profit=110)}
    account = FakeAccount(positions)

    stop_monitor.check_positions(account, bad_price)

    assert account.exit_calls == []
    assert account.positions == positions
    assert capsys.readouterr().out.strip()  # A helpful validation message


def test_check_positions_skips_unsupported_position_and_continues(capsys):
    account = FakeAccount({
        1: {**long_position(90), "type": "sell"},
        2: long_position(stop_loss=90),
    })

    stop_monitor.check_positions(account, 85)

    assert account.exit_calls == [(2, 85)]
    assert 1 in account.positions
    assert "Skipping position 1" in capsys.readouterr().out


def test_check_positions_skips_missing_field_and_continues(capsys):
    account = FakeAccount({
        1: {"type": "buy", "stop_loss": 90},  # Missing take_profit
        2: long_position(stop_loss=90),
    })

    stop_monitor.check_positions(account, 85)

    assert account.exit_calls == [(2, 85)]
    assert 1 in account.positions
    assert "Missing key" in capsys.readouterr().out


def test_check_positions_preserves_unaffected_position_data():
    positions = {1: long_position(stop_loss=80, take_profit=120)}
    account = FakeAccount(positions)
    stop_monitor.check_positions(account, 100)
    assert account.positions == positions


def test_check_positions_converts_numeric_price_strings():
    """DESIRED: validate_number('85') returns 85.0; use that conversion.

    This may FAIL on the archived implementation, where the original string
    is compared directly with numeric stop/take-profit values.
    """
    account = FakeAccount({1: long_position(stop_loss=90)})
    stop_monitor.check_positions(account, "85")
    assert account.exit_calls == [(1, 85.0)]
    assert account.positions == {}


# ---------------------------------------------------------------------------
# 3. account_check(): asynchronous polling, recovery, and shutdown
# ---------------------------------------------------------------------------


def test_account_check_stopped_before_first_poll_closes_exchange(fake_async_exchange):
    account = FakeAccount()
    stop_event = StopAfterWaits(1)
    stop_event.stopped = True

    asyncio.run(stop_monitor.account_check(account, stop_event, interval=0.25))

    assert fake_async_exchange.created_with == [{"enableRateLimit": True}]
    assert fake_async_exchange.fetch_symbols == []
    assert fake_async_exchange.close_count == 1
    assert stop_event.wait_calls == []


def test_account_check_polls_once_and_waits_at_requested_interval(fake_async_exchange):
    account = FakeAccount({1: long_position(90, 110)})
    fake_async_exchange.responses = [{"last": 100}]
    stop_event = StopAfterWaits(1)

    asyncio.run(stop_monitor.account_check(account, stop_event, interval=0.25))

    assert fake_async_exchange.fetch_symbols == ["BTC/USD"]
    assert account.exit_calls == []
    assert stop_event.wait_calls == [0.25]
    assert fake_async_exchange.close_count == 1


def test_account_check_can_poll_multiple_times_and_trigger_exit(fake_async_exchange):
    account = FakeAccount({1: long_position(90, 110)})
    fake_async_exchange.responses = [{"last": 100}, {"last": 90}, {"last": 85}]
    stop_event = StopAfterWaits(3)

    asyncio.run(stop_monitor.account_check(account, stop_event, interval=0.1))

    assert fake_async_exchange.fetch_symbols == ["BTC/USD"] * 3
    assert account.exit_calls == [(1, 90)]
    assert account.positions == {}
    assert stop_event.wait_calls == [0.1, 0.1, 0.1]
    assert fake_async_exchange.close_count == 1


def test_account_check_uses_ticker_price_for_take_profit(fake_async_exchange):
    account = FakeAccount({1: long_position(90, 110)})
    fake_async_exchange.responses = [{"last": 111}]
    stop_event = StopAfterWaits(1)

    asyncio.run(stop_monitor.account_check(account, stop_event, interval=0))

    assert account.exit_calls == [(1, 111)]
    assert fake_async_exchange.close_count == 1


def test_account_check_recovers_after_network_error(fake_async_exchange, capsys):
    account = FakeAccount({1: long_position(stop_loss=90)})
    fake_async_exchange.responses = [
        stop_monitor.ccxt.NetworkError("simulated network outage"),
        {"last": 85},
    ]
    stop_event = StopAfterWaits(2)

    asyncio.run(stop_monitor.account_check(account, stop_event, interval=0))

    assert len(fake_async_exchange.fetch_symbols) == 2
    assert account.exit_calls == [(1, 85)]
    assert "Fetch failed" in capsys.readouterr().out
    assert fake_async_exchange.close_count == 1


def test_account_check_invalid_ticker_price_is_ignored(fake_async_exchange, capsys):
    account = FakeAccount({1: long_position(stop_loss=90)})
    fake_async_exchange.responses = [{"last": None}, {"last": 85}]
    stop_event = StopAfterWaits(2)

    asyncio.run(stop_monitor.account_check(account, stop_event, interval=0))

    assert account.exit_calls == [(1, 85)]
    assert capsys.readouterr().out.strip()
    assert fake_async_exchange.close_count == 1


def test_account_check_closes_exchange_on_unexpected_fetch_error(fake_async_exchange):
    fake_async_exchange.responses = [RuntimeError("unexpected exchange error")]
    account = FakeAccount()
    stop_event = StopAfterWaits(1)

    with pytest.raises(RuntimeError, match="unexpected exchange error"):
        asyncio.run(stop_monitor.account_check(account, stop_event, interval=0))

    assert fake_async_exchange.close_count == 1


def test_account_check_closes_exchange_when_ticker_missing_last(fake_async_exchange):
    """CURRENT behaviour: malformed payload raises KeyError, but cleanup runs.

    Whether to recover and keep monitoring instead is a design decision.
    """
    fake_async_exchange.responses = [{"not_last": 85}]
    account = FakeAccount({1: long_position(stop_loss=90)})
    stop_event = StopAfterWaits(1)

    with pytest.raises(KeyError, match="last"):
        asyncio.run(stop_monitor.account_check(account, stop_event, interval=0))

    assert account.exit_calls == []
    assert fake_async_exchange.close_count == 1


def test_account_check_closes_exchange_if_position_processing_fails(fake_async_exchange, monkeypatch):
    fake_async_exchange.responses = [{"last": 85}]
    account = FakeAccount({1: long_position(stop_loss=90)})
    stop_event = StopAfterWaits(1)

    def fail_check_positions(*args, **kwargs):
        raise RuntimeError("simulated account processing error")

    monkeypatch.setattr(stop_monitor, "check_positions", fail_check_positions)
    with pytest.raises(RuntimeError, match="simulated account processing error"):
        asyncio.run(stop_monitor.account_check(account, stop_event, interval=0))
    assert fake_async_exchange.close_count == 1


def test_account_check_closes_exchange_if_wait_fails(fake_async_exchange):
    fake_async_exchange.responses = [{"last": 100}]
    account = FakeAccount()

    class FailingWait:
        def is_set(self):
            return False

        def wait(self, interval):
            raise RuntimeError("simulated wait failure")

    with pytest.raises(RuntimeError, match="simulated wait failure"):
        asyncio.run(stop_monitor.account_check(account, FailingWait(), interval=0.1))
    assert fake_async_exchange.close_count == 1


def test_account_check_closes_exchange_on_task_cancellation(fake_async_exchange, monkeypatch):
    """Cancellation must not leave the async ccxt exchange unclosed."""
    async def fetch_forever(symbol):
        fake_async_exchange.fetch_symbols.append(symbol)
        await asyncio.Event().wait()

    monkeypatch.setattr(fake_async_exchange, "fetch_ticker", fetch_forever)
    account = FakeAccount()
    stop_event = StopAfterWaits(1)

    async def cancel_monitor():
        task = asyncio.create_task(stop_monitor.account_check(account, stop_event))
        await asyncio.sleep(0)  # Give the task a chance to enter fetch_ticker
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(cancel_monitor())
    assert fake_async_exchange.close_count == 1


# ---------------------------------------------------------------------------
# 4. run_monitor(): synchronous entry point
# ---------------------------------------------------------------------------


def test_run_monitor_starts_async_monitor_and_returns_when_stopped(fake_async_exchange):
    account = FakeAccount({1: long_position(stop_loss=90)})
    fake_async_exchange.responses = [{"last": 85}]
    stop_event = StopAfterWaits(1)

    assert stop_monitor.run_monitor(account, stop_event) is None

    assert account.exit_calls == [(1, 85)]
    assert fake_async_exchange.fetch_symbols == ["BTC/USD"]
    assert fake_async_exchange.close_count == 1
