# Voldiguard

Voldiguard is a **paper-trading** Python project using Kraken market data through CCXT. It implements a simulated account, financial calculations, basic strategy signals, OHLCV validation, and a background protective-exit monitor. It does not place real orders.

## Install (Python 3.12 or newer)

From the repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pip install pytest pytest-cov
```

The application loads Kraken market information on import, so running it normally requires network access. Tests mock external exchange behavior and should not place orders.

## Run

```powershell
python main.py --mode both    # Bounce-back + breakout (previous main0.py)
python main.py --mode bounce  # Bounce-back only (previous main1.py)
python main.py --help
```

The original mode-specific starting cash defaults are kept; override them with `--cash 20000`. Terminal commands: `portfolio` displays account state, `end`, `stop`, or `exit` quits; bounce-only mode also recognizes `close`, `return`, and `cancel`.

## Tests

```powershell
python -m pytest -q -ra
python -m pytest --cov=voldiguard --cov-branch --cov-report=term-missing
```

Tests live under `tests/unit/` and `tests/integration/`. Some tests intentionally record known display-formatting behavior as an expected failure. Check pytest's `xfailed`/`xpassed` counters as well as passes.

## Package map

- `voldiguard/config.py` — time, schema, and filesystem settings
- `voldiguard/exchange.py` — the CCXT instance, ticker and precision helpers
- `voldiguard/validation.py` — generic numeric validators
- `voldiguard/data/` — fetch OHLCV, CSV conversion, validator and chart DataFrame converter
- `voldiguard/trading/` — simulated account, money calculations, protection monitor
- `voldiguard/strategies/` — independent breakout and bounce-back signals
- `voldiguard/app/` — one trading loop and user interaction
- `scripts/` — optional experiments/demos, not part of the live runner
- `docs/` — architecture notes and migration record

## Known follow-ups

This reorganisation mostly moves code and updates imports. It does **not** redesign the existing financial logic. The known issues worth reviewing separately are: import-time `load_markets`, account cash/position updates not fully inside one lock, CLI formatting coupled to trade execution, and the combined strategy loop's position-count check being outside the per-strategy loop.
