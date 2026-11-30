# Voldiguard — reorganised project

This archive retains the original trading and validation logic. The source files have been
relocated into modules matching the requested layout, and imports have been updated.
No trading algorithms, stop-loss conditions, function bodies or class bodies were rewritten.

## Install and run

From the `Voldiguard` project directory:

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python main.py
```

A Windows-specific `venv/` from the uploaded ZIP was omitted because it is machine-specific;
reconstruct it with the commands above.

## File moves

- `voldiguard/config.py` → `voldiguard/data_validation.py`; its existing constants are provided
  by `voldiguard/settings.py` and the validator's original code is intact.
- `voldiguard/calculation.py` → `voldiguard/validation.py` + `voldiguard/money.py` (split by functions).
- `voldiguard/trade.py` → `voldiguard/paper_account.py`.
- `voldiguard/account_monitor.py` → `voldiguard/stop_monitor.py`.
- `strategys/_01.py` → `voldiguard/strategies/breakout.py`.
- `data/raw_data/*` → `data/raw/*`.
- `Voldiguard Vault/` → `notes/` (Obsidian configuration included).
- `sessions/_01` → `notes/sessions/_01`.

## Compatibility and constraints

- The existing `Account` and `Config` **class declarations are unchanged** as requested.
  Public aliases `from modules import PaperAccount, OhlcvValidator` expose the desired names
  without rewriting either class. Existing imports inside the project use the original names.
- Both the market data module and the account use the shared **synchronous** Kraken instance
  in `voldiguard/exchange.py`. The asynchronous watcher still opens its own **asynchronous**
  exchange instance: a synchronous ccxt object cannot be reused for async calls without
  changing the watcher's logic.
- Only imports, moving existing top-level initialisation into dedicated modules, and
  moving existing constants and function definitions into the requested modules were done.
  The bodies of all original functions and classes are untouched.
- `main.py` still refers to `strategys._01.breakout_signal(...)`; the new strategies package
  supplies that name as an import alias, without modifying the function call.
- The `.git/` history and the original Obsidian vault were preserved. The Windows `venv/`,
  generated Python bytecode, and machine-specific `.idea/` folder were left out.
- An empty `tests/` directory has been created; no tests were present in the upload.
- The external Kraken API and end-to-end trading loop have **not** been tested here.

## Running imports in your own code

```python
from voldiguard.market_data import closed_candles
from voldiguard.paper_account import Account
from voldiguard import PaperAccount, OhlcvValidator
from voldiguard.strategies.breakout import breakout_signal
```
