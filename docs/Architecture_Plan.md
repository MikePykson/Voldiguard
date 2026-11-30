# Voldiguard — Architecture and Folder Refactor Plan

> Based on the `Voldiguard.zip` uploaded in this conversation, reviewed 28 November 2026. A proposed design, not changes applied to the code.

## The objective

Keep the application easy to navigate and maintain without over-engineering. Group code by **responsibility**, not by whether it is a function, class, or helper. Keep external services at the edge. Preserve the currently passing tests during migration.


## Save-for-later progress checklist

- [ ] Create a clean Git checkpoint and run the full test suite
- [ ] Move tests into a dedicated `tests/` package without changing behaviour
- [ ] Merge the two main entry points into one configurable runner
- [ ] Separate fetching, CSV I/O and interactive market-data prompting
- [ ] Organise `voldiguard/data`, `voldiguard/trading`, and `voldiguard/strategies`
- [ ] Move formatting and exchange helpers away from account state changes
- [ ] Remove import-time exchange setup and review position-limit/thread-safety concerns
- [ ] Update README, installation, and GitHub presentation

> Work through **one checkbox per change/commit**. Re-run the unit and integration tests after each move.

## Recommended target structure

```text
Voldiguard/
├── README.md
├── pyproject.toml                   # later: dependencies, build and pytest settings
├── .gitignore
├── voldiguard/                     # rename existing `modules` package
│   ├── __init__.py
│   ├── config.py                    # project paths, candle schema, runtime defaults
│   ├── validation.py                # generic numeric validation only
│   ├── exchange.py                  # create/configure exchange clients
│   ├── data/
│   │   ├── __init__.py
│   │   ├── market_data.py           # fetch OHLCV, fetch closed candles
│   │   ├── ohlcv_validator.py       # validate OHLCV CSV/candle data, clean rows
│   │   ├── csv_io.py                # convert/write/read OHLCV CSV data
│   │   └── chart_data.py           # optional mplfinance DataFrame conversion
│   ├── trading/
│   │   ├── __init__.py
│   │   ├── account.py               # Account, TradeError, position state
│   │   ├── money.py                 # pure financial calculations
│   │   └── stop_monitor.py         # protective exit rules + monitoring loop
│   ├── strategies/
│   │   ├── __init__.py
│   │   ├── breakout.py
│   │   └── bounce_back.py
│   └── app/
│       ├── __init__.py
│       ├── runner.py                # one trading loop with configurable strategies
│       └── cli.py                   # user input and human-readable display
├── scripts/
│   └── live_feed_demo.py           # unfinished exploration, not core package
├── tests/
│   ├── conftest.py                  # shared fixtures where actually useful
│   ├── unit/
│   │   ├── test_validation.py
│   │   ├── test_money.py
│   │   ├── test_paper_account.py
│   │   ├── test_data_validation.py
│   │   ├── test_market_data.py
│   │   ├── test_stop_monitor.py
│   │   ├── test_breakout.py
│   │   └── test_bounce_back.py
│   └── integration/
│       ├── test_data_pipeline.py
│       ├── test_strategy_execution.py
│       ├── test_trade_lifecycle.py
│       └── test_failure_recovery.py
├── data/
│   ├── raw/
│   └── clean/
└── docs/                            # architecture, testing, examples; Obsidian-compatible
```

This is a *target*, not a requirement to create every file immediately. In particular, `chart_data.py` can be deferred until you work on visualisation.

## File-by-file decisions

| Existing file | Destination | Decision | Reason |
|---|---|---|---|
| `main_scripts/main0.py`, `main_scripts/main1.py` | `voldiguard/app/runner.py`, `voldiguard/app/cli.py` | **Merge, then split by responsibility** | Both contain the same polling/thread/shutdown/input pattern; only strategy choice, settings, and stop-command aliases differ. One parameterised runner; one CLI handler. |
| `modules/market_data.py` | `voldiguard/data/market_data.py`, `voldiguard/data/csv_io.py`, `voldiguard/app/cli.py` | **Split responsibilities** | `ohlcv_data`/`closed_candles` fetch data; `file_convert` writes CSV; `repeat_ohlcv_data` uses `input()` and belongs at the UI edge. |
| `modules/data_validation.py` | `voldiguard/data/ohlcv_validator.py` | **Move, rename symbols later** | The `Config` class validates and cleans OHLCV files; it is not general application configuration. Consider `OhlcvValidator` and `OhlcvError` as clearer names after tests are updated. |
| `modules/mplfinance_data_converter.py` | `voldiguard/data/chart_data.py` | **Move, optional** | Converts candles into a DataFrame for plotting; keep plotting separate from fetching and validation. |
| `modules/paper_account.py` | `voldiguard/trading/account.py` and helper moves to `exchange.py` or `data/market_data.py` | **Keep Account together, relocate helpers** | `Account`, buy/exit/history/fees form one coherent class. `current_market_value`, `precise_amount`, `precise_price` wrap the exchange and don't belong to account state. Printing trade confirmations should eventually move to CLI. |
| `modules/money.py` | `voldiguard/trading/money.py` | **Keep together** | Pure position values, fees, proceeds, portfolio value, P/L; already cohesive. |
| `modules/stop_monitor.py` | `voldiguard/trading/stop_monitor.py` | **Keep together** | Exit checking, position scanning, async watcher belong to protective monitoring; no reason to split yet. |
| `modules/exchange.py` | `voldiguard/exchange.py` | **Keep; refactor initialization later** | Shared exchange client and `load_markets` at import complicate tests. Introduce explicit creation/setup or dependency injection in a separate change. |
| `modules/settings.py` | `voldiguard/config.py` | **Rename** | Real settings and path constants; clearer distinction from the `Config` OHLCV validator. |
| `modules/validation.py` | `voldiguard/validation.py` | **Keep core, separate extras** | Preserve `validate_number`, `require_number`, `validate_list`. `sigmoid` belongs in a learning/ML module, not trading input validation. Review usage before removing other helpers. |
| `modules/strategies/breakout.py`, `bounce_back.py` | `voldiguard/strategies/` | **Keep separate** | They implement distinct strategies with distinct signals and parameters. Do not merge them. |
| `modules/live_feed(Unfinished).py` | `scripts/live_feed_demo.py` or `experiments/` | **Remove from production package** | Unfinished demo directly fetches and plots data on import. Keep as a clearly marked learning experiment. |
| `modules/tests/*` | `tests/unit/*` | **Move tests out of package** | Test code should live beside, not inside, the installable application. Put integration tests under `tests/integration/`. |
| `data/raw_data`, top-level `raw_data`, other leftover folders | `data/raw` plus `data/clean` | **Consolidate after checking contents** | The ZIP has multiple raw-data locations. Back up, compare contents, choose one canonical location, then remove redundant copies. |

## Recommended module boundaries

- `config.py`: configuration values; no network requests, input prompts or trading loops.
- `validation.py`: validate primitives; no exchange/API access.
- `exchange.py`: creation and formatting/precision via CCXT; avoid networking during import.
- `data/market_data.py`: fetch and return candle data; should not prompt users or save CSV automatically.
- `data/ohlcv_validator.py`: check candle schema and business rules; validate/clean records.
- `data/csv_io.py`: read/write CSV; no strategy decisions.
- `trading/money.py`: numerical calculations, no prints, APIs or state changes.
- `trading/account.py`: account state transitions (buy/exit), fee selection and history; no CLI messages eventually.
- `trading/stop_monitor.py`: decide whether protection levels trigger and poll a price source.
- `strategies/`: decide whether known candles produce a signal; no order execution or exchange calls.
- `app/runner.py`: connect modules and enforce limits (e.g., max open positions), polling, shutdown.
- `app/cli.py`: terminal commands and human-readable output; future GUI should consume the same account/service logic.

## Safe migration order

1. **Checkpoint**: commit your working code and run `python -m pytest -q -ra`.
2. **Move the tests**: put unit tests at `tests/unit/`, integration tests at `tests/integration/`; make imports/run configuration work again.
3. **Merge entry points**: convert `main0.py` and `main1.py` to one configurable runner; only then move prompts and printing into a CLI module. Both supported modes should still run.
4. **Split `market_data.py`**: move `file_convert` to CSV I/O and `repeat_ohlcv_data` to CLI. Test after each move.
5. **Organise production package**: rename `modules` to `voldiguard` and move related modules into `data/`, `trading/`, `strategies/`. Fix imports and monkeypatch targets; rerun the full suite.
6. **Move account exchange helpers**: relocate market-price and precision wrappers, with tests before and after. Do not simultaneously redesign account calculation logic.
7. **Remove import-time side effects and output coupling**: create/configure exchange explicitly; separate business logic from formatting. Handle display failures without ambiguity about trade success.
8. **Polish**: remove only verified-unused helpers/files; add type hints and docstrings, format with Ruff/Black if desired, update README and packaging.

After *each step*: run `python -m pytest -q -ra` and verify `XPASS`/`XFAIL`/skips, then make one small Git commit. A moving/import failure is not a trading-logic failure; don't change algorithms merely to make a path change pass.

## High-value correctness concerns observed in the uploaded code

These are separate from file placement and should be addressed in targeted follow-up changes.

- The two entry points duplicate the trading loop; `main0.py` can evaluate two strategies after checking the position count only once. With four open positions, two signals may exceed a maximum of five.
- `_open_position()` adds the position under `_lock`, then subtracts cash after leaving the lock. That creates an opportunity for concurrent operations to observe inconsistent state. Treat state updates as an atomic operation.
- `paper_account.py` formats and prints trade messages inside account execution; formatting failures can make a successful state change look like a failed call.
- `exchange.py` calls `load_markets()` at module import; this causes unintended network dependency for imports/tests.
- `README.md` references `main.py`, which is absent in the uploaded ZIP; it also describes an older project snapshot.
- `data_validation.Config` is a misleading name: `config.py` should hold configuration while the OHLCV validator gets a descriptive name.

## What NOT to do

- Don't merge `money.py` into `account.py` just to reduce the number of files; standalone calculation functions are useful and independently testable.
- Don't merge strategies into one file; they are naturally independent.
- Don't introduce a repository-wide abstract class, plugins, a database, or a `src/` layout until you have a concrete need. A simple package is perfectly presentable.
- Don't move every file and change all imports in one unreviewable commit.
- Don't delete older data/notes folders until you've checked contents and verified they aren't tracked or referenced.

## Where I'd start

**First refactor:** merge `main0.py` and `main1.py` into a single runner controlled by a list of enabled strategies, while preserving your current behavior. This removes the largest duplication and will later let both a CLI and GUI use the same trading engine.
