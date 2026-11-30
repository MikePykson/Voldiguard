# Voldiguard — Integration Testing Guide

> [!info] What this folder tests
> This suite uses your **real Voldiguard Python modules together**, with a deterministic `FakeExchange` in place of Kraken. No live market access, real orders, or modification of your regular `../../../data/raw` and `../../../data/clean` folders is required.

## Install this folder

Place the entire `integration/` folder inside your current `Voldiguard/modules/tests/` directory:

```text
Voldiguard/
├── modules/
│   ├── market_data.py
│   ├── paper_account.py
│   ├── money.py
│   ├── data_validation.py
│   ├── stop_monitor.py
│   ├── strategies/
│   └── tests/
│       ├── test_money.py
│       └── integration/
│           ├── conftest.py
│           ├── test_trade_lifecycle.py
│           ├── test_strategy_execution.py
│           ├── test_data_pipeline.py
│           ├── test_failure_recovery.py
│           └── README.md
```

From the **project root**, run:

```bash
python -m pytest voldiguard/tests/g -v -ra
```

To focus on one layer at a time:

```bash
python -m pytest voldiguard/tests/g/test_trade_lifecycle.py -v -ra
python -m pytest voldiguard/tests/g/test_strategy_execution.py -v -ra
python -m pytest voldiguard/tests/g/test_data_pipeline.py -v -ra
python -m pytest voldiguard/tests/g/test_failure_recovery.py -v -ra
```

If the project does not already have dependencies installed:

```bash
python -m pip install -r requirements.txt pytest
```

## Recommended reading order

1. [[test_trade_lifecycle.py]] — From strategy signal to exit and final profit
2. [[test_strategy_execution.py]] — Market candles produce trading decisions
3. [[test_data_pipeline.py]] — Exchange rows become validated and cleaned CSV
4. [[test_failure_recovery.py]] — A failed operation must not corrupt account state
5. [[conftest.py]] — How shared fixtures wire real modules to the fake exchange

## What's real and what's fake?

- **Real:** `market_data.closed_candles`, `file_convert`, `data_validation.Config`, `breakout_signal`, `bounce_back`, `Account`, `money` calculations, and `stop_monitor.check_positions`.
- **Fake:** CCXT's synchronous Kraken client. The fake supplies deterministic candles, prices, market rules and fees. That makes the suite fast, reproducible and completely offline.
- **Not exercised:** The infinite polling loops inside `../../../main_scripts/main0.py` and `main1.py`, async Kraken connections, exchange-specific real-world precision/slippage, or genuine order execution. `Account` is paper trading only.

## What each file checks

| File | Essential behaviour | Known limitations |
|---|---|---|
| `test_trade_lifecycle.py` | Strategy → `buy_cash()` → `check_positions()` → account and fee reconciliation | Does not run the GUI or a real poll thread |
| `test_strategy_execution.py` | Breakout/bounce-back signals from closed candles and trade levels | Calls strategies directly; doesn't run `main0.py`'s dispatcher |
| `test_data_pipeline.py` | `closed_candles()` → `file_convert()` → `Config(...).clean()` | Fake source data; no actual Kraken requests |
| `test_failure_recovery.py` | Rejected inputs, network exceptions, invalid exits, fee errors, and unchanged ledgers | Formatting issue explicitly marked `xfail` |

## Candle-limit compatibility note

The uploaded `market_data.py` calls `.is_integer()` on the validated limit. This **works in Python 3.12+** (including the Python 3.14 version you've been using), because modern Python `int` objects support `is_integer()`. Older Python versions may behave differently. The integration suite passes this path in a Python 3.13 offline run; you do **not** need to change the method just to accommodate these tests on Python 3.14.

A future refactor could explicitly normalize the candle count to an integer after validation to make the intended type clearer and improve portability. That is optional, not a current test failure.

## Known deferred issue

`test_known_gap_display_formatting_failure_must_not_leave_partial_open` is marked **XFAIL** (`expected failure`), because your `_open_position()` currently writes a position before formatting its display message. If formatting crashes, the account can end up partially modified. You decided to defer display restructuring until a future GUI; this is tracked here so it isn't forgotten.

- `XFAIL` means a known expected failure, not a passing test.
- `XPASS` with strict xfail will fail the suite: that's a signal the known issue may have been resolved, and the marker needs review.
- Do **not** delete tests just to get a green report. Confirm the expected behaviour before changing tests or implementation.

## How the fixtures work

The `conftest.py` file handles **pytest fixtures**:

- `exchange_stub` constructs one fake Kraken object and injects it into **both** `market_data.exchange` and `paper_account.broker`.
- `account` creates a new, real paper account with $20,000 of simulated cash.
- `output_dirs` redirects CSV output to `tmp_path`, preventing test results from overwriting real files.
- `make_candle`, `breakout_rows` and `bounce_rows` build deterministic OHLCV examples.

Notice that we do **not** mock `money.net_profit()` or `Account.exit()` in the lifecycle tests. Doing so would stop us testing their integration.

## Debugging workflow

1. Run a single file with `-v -ra`.
2. Find the **first distinct failure**, not just the total failure count.
3. Identify the boundary between modules where it arose.
4. Decide the intended behaviour, then update **production code yourself**.
5. Rerun that test and the full suite.
6. Use `--cov=modules --cov-branch --cov-report=term-missing` after functionality is correct.

> [!warning] Coverage isn't correctness
> High coverage means code paths were executed. It doesn't prove account safety, financial correctness, thread safety, strategy performance, or absence of look-ahead bias in the entire application.

## Future portfolio improvements

- Extract a reusable **process-new-closed-candle** function from `main0.py` / `main1.py`, so signal dispatch can be integration-tested without running an infinite loop.
- Enforce the five-open-position limit **per order**, not only once before processing multiple strategy signals.
- Review ledger atomicity and output formatting before building the GUI.
- Add deterministic concurrency tests for account balance updates, plus a separate opt-in live Kraken smoke test (outside this offline suite).
- Keep `../../../README.md`, dependency installation, and entry points accurate for your GitHub portfolio.
