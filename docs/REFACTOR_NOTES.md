# Structural refactor notes

## Intent

Module bodies for finance, candle validation, strategies, and stop monitoring were kept as they were. This change is mainly relocation, import updates, and a unified application entry point.

## File moves

| Old | New |
|---|---|
| `voldiguard/settings.py` | `voldiguard/config.py` |
| `voldiguard/data/data_validation.py` | `voldiguard/data/ohlcv_validator.py` |
| `voldiguard/data/mplfinance_data_converter.py` | `voldiguard/data/chart_data.py` |
| `voldiguard/data/market_data.py` (`file_convert`) | `voldiguard/data/csv_io.py` |
| `voldiguard/data/market_data.py` (`repeat_ohlcv_data`) | `voldiguard/app/cli.py` |
| `voldiguard/trading/paper_account.py` | `voldiguard/trading/account.py` |
| `voldiguard/trading/paper_account.py` (exchange helpers) | `voldiguard/exchange.py` plus thin account adapters |
| `main_scripts/main0.py`, `main_scripts/main1.py` | One `voldiguard/app/runner.py`, with `voldiguard/app/cli.py` and `main.py` |
| `voldiguard/live_feed(Unfinished).py` | `scripts/live_feed_demo.py` |
| `tests/abra.py` | `scripts/validation_demo.py` |
| `tests/test_*.py` | `tests/unit/test_*.py` |
| `data/raw_data/*` | Duplicate content already in `data/raw/*` |

## Decisions kept intentionally unchanged

- The existing validator is still named `Config` internally; it is now in `ohlcv_validator.py`. Renaming the class itself would be a separate API change.
- Account helpers have thin wrappers so older fake-broker tests can still patch account-level symbols.
- No trade-calculation, strategy, or monitoring algorithm was changed.
- The original `file_convert` prompts for a filename if its `filename` flag is enabled. For complete separation of UI from data I/O, move this prompt in a later small change.
- The two launch scripts now select a strategy mode in one runner. Their distinct default cash and manual stop-command aliases remain.
- The launch loop and financial functions have the same known correctness limitations as before this refactor.

## Verify on your machine

```powershell
python -m pip install -r requirements.txt
python -m pip install pytest pytest-cov
python -m pytest -q -ra
python main.py --help
```

The ZIP excludes `.git`, `.venv`, `.idea`, `.coverage`, and caches intentionally. The original ZIP remains available as a backup.

## Verification in this environment

- All relocated unchanged core function/class definitions were checked for identical Python AST against the uploaded archive.
- The merged runner has three additional tests (two existing launch modes and invalid mode).
- Complete suite in an isolated offline environment: **434 passed, 2 expected failures**.
- `ccxt` was unavailable in the build environment, so an **external temporary stand-in** for the CCXT import was used to run pytest. It is **not included** in this ZIP. Run the tests locally with the real `ccxt` package to confirm the results.
- Python syntax compilation, CLI `--help` and core package import smoke checks also succeeded in the isolated environment.
- Full live Kraken execution has not been checked; this remains a paper-trading project.
