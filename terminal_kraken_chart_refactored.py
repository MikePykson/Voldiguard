"""Terminal OHLCV chart for the Voldiguard project.

Put this file beside main.py, with your existing modules/ folder alongside it.
Requires the small backwards-compatible changes to modules/market_data.py
included in Voldiguard_chart_update.zip.
"""

import math
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path


# --------------------------- SETTINGS ---------------------------
SYMBOL = "BTC/USD"           # Kraken trading pair.
TIMEFRAME = "1d"            # E.g. "5m", "1h", "1d".
CANDLE_COUNT = 60            # Most Kraken OHLCV queries are limited to 720 candles.
PRICE_FIELD = "close"        # "open", "high", "low", "close" or "volume".

START_DATE = None            # E.g. "2026-10-01" (UTC); None = no lower bound.
END_DATE = None              # E.g. "2026-10-31" (UTC); includes this whole day.

GRAPH_HEIGHT = 18            # Graph height in terminal rows.
MAX_GRAPH_WIDTH = 110        # Graph width in terminal characters.
DATE_LABEL_EVERY = 10        # Try a label every 10 data points.
DATE_FORMAT = "%d %b"      # For 5m data, "%H:%M" may be more helpful.
PRICE_MIN = None            # None = automatically choose the lower Y-axis value.
PRICE_MAX = None            # None = automatically choose the upper Y-axis value.

USE_CUSTOM_DATA = False     # True = use CUSTOM_POINTS without contacting Kraken.
CUSTOM_POINTS = [
    ("2026-10-25", 64000),
    ("2026-10-26", 65500),
    ("2026-10-27", 64800),
    ("2026-10-28", 67000),
    ("2026-10-29", 66300),
    ("2026-10-30", 68000),
]


def get_data():
    """Return aligned date and value lists for the graph.

    For Kraken data, rely on the EXISTING modules to fetch, unpack, validate,
    and clean the candles; don't repeat that logic in the chart file.
    """
    if USE_CUSTOM_DATA:
        # Each tuple already contains a date and a value, so no CSV pipeline
        # is needed. 'zip(*...)' separates the pairs into two sequences.
        if not CUSTOM_POINTS:
            raise ValueError("CUSTOM_POINTS cannot be empty.")
        date_texts, raw_values = zip(*CUSTOM_POINTS)
        dates = [datetime.fromisoformat(text) for text in date_texts]
        values = [float(value) for value in raw_values]
    else:
        # Import here: custom-data mode does not need to load Kraken markets.
        from modules import market_data
        from modules.config import Config

        if PRICE_FIELD not in {"open", "high", "low", "close", "volume"}:
            raise ValueError("PRICE_FIELD must be open, high, low, close, or volume.")
        if not 2 <= CANDLE_COUNT <= 720:
            raise ValueError("CANDLE_COUNT must be between 2 and 720.")

        # Convert optional date strings into UTC-day boundaries.
        start = datetime.strptime(START_DATE, "%Y-%m-%d") if START_DATE else None
        end = datetime.strptime(END_DATE, "%Y-%m-%d") + timedelta(days=1) if END_DATE else None
        if start and end and start >= end:
            raise ValueError("START_DATE must be on or before END_DATE.")

        # Kraken's 'since' argument expects milliseconds since the Unix epoch.
        # When only an end date is set, request a window preceding that date.
        since = None
        if start:
            since = int(start.replace(tzinfo=timezone.utc).timestamp() * 1000)
        elif end:
            step_ms = market_data.exchange.parse_timeframe(TIMEFRAME) * 1000
            since = int(end.replace(tzinfo=timezone.utc).timestamp() * 1000) - (CANDLE_COUNT + 2) * step_ms

        # Your market_data module downloads and unpacks OHLCV candles.
        raw = market_data.ohlcv_data(SYMBOL, TIMEFRAME, CANDLE_COUNT, since=since)

        # Use a separate CSV name so the chart NEVER overwrites your existing
        # raw_data/ohlcv.csv or clean_data/clean_ohlcv.csv project files.
        raw_path = market_data.file_convert(raw, output_name="chart_ohlcv.csv")

        # Your Config class handles schema/number/timestamp validation and
        # returns a Pandas DataFrame with parsed dates and numeric columns.
        df = Config(raw_path).clean()

        # Config stores UTC timestamps as timezone-naive datetime values.
        # Filtering against similarly naive midnight boundaries is consistent.
        if start:
            df = df[df["timestamp"] >= start]
        if end:
            df = df[df["timestamp"] < end]

        dates = df["timestamp"].tolist()  # Pandas Timestamp objects support strftime().
        values = df[PRICE_FIELD].tolist()

    # The drawing routine requires two usable points in chronological order.
    if len(values) < 2:
        raise ValueError("Not enough candles in the selected dates. Try more candles or a different date range.")
    if not all(math.isfinite(value) for value in values):
        raise ValueError("Graph values must be finite numbers.")
    if any(b < a for a, b in zip(dates, dates[1:])):
        raise ValueError("Dates must be in chronological order.")

    return dates, values


def make_chart(dates, values):
    """Draw a terminal chart using a 2D canvas (list of character lists)."""
    height = max(3, GRAPH_HEIGHT)
    width = max(2, min(MAX_GRAPH_WIDTH, max(45, len(values) * 2 - 1)))

    # Scale actual prices onto terminal rows: row 0 is the TOP of the graph.
    data_low, data_high = min(values), max(values)
    padding = max((data_high - data_low) * 0.05, abs(data_high) * 0.001, 0.01)
    low = float(PRICE_MIN) if PRICE_MIN is not None else data_low - padding
    high = float(PRICE_MAX) if PRICE_MAX is not None else data_high + padding
    if high <= low:
        raise ValueError("PRICE_MAX must be greater than PRICE_MIN.")

    def y_for(value):
        # (high - value) reverses the Y-axis: higher prices have smaller rows.
        y = round((high - value) / (high - low) * (height - 1))
        return max(0, min(height - 1, y))  # Keep points inside the graph.

    x_points = [round(i * (width - 1) / (len(values) - 1)) for i in range(len(values))]
    y_points = [y_for(value) for value in values]
    canvas = [[" "] * width for _ in range(height)]

    # Connect neighbouring points, filling the spaces between them.
    for x0, x1, y0, y1 in zip(x_points, x_points[1:], y_points, y_points[1:]):
        if x0 == x1:
            for y in range(min(y0, y1), max(y0, y1) + 1):
                canvas[y][x0] = "│"
            continue

        previous_y = y0
        for x in range(x0, x1 + 1):
            fraction = (x - x0) / (x1 - x0)
            y = round(y0 + (y1 - y0) * fraction)  # Linear interpolation.
            for gap_y in range(min(previous_y, y) + 1, max(previous_y, y)):
                canvas[gap_y][x] = "│"
            canvas[y][x] = "─" if y0 == y1 else ("╱" if y1 < y0 else "╲")
            previous_y = y

    for x, y in zip(x_points, y_points):
        canvas[y][x] = "●"  # Highlight actual values over the connecting line.

    # Print price labels (Y-axis) to the left of each canvas row.
    output = [
        f"{high - row * (high - low) / (height - 1):>12,.2f} ┤ {''.join(line)}"
        for row, line in enumerate(canvas)
    ]
    axis_prefix = " " * 15
    output.append(axis_prefix + "└" + "─" * width)

    # Place a date underneath every Nth point, avoiding overlapping labels.
    ticks = [" "] * width
    labels = [" "] * width
    indexes = sorted(set(range(0, len(dates), max(1, DATE_LABEL_EVERY))) | {len(dates) - 1})
    for i in indexes:
        x = x_points[i]
        ticks[x] = "┬"
        label = dates[i].strftime(DATE_FORMAT)
        if len(label) > width:
            continue
        start = max(0, min(width - len(label), x - len(label) // 2))
        if all(ch == " " for ch in labels[max(0, start - 1):min(width, start + len(label) + 1)]):
            labels[start:start + len(label)] = label

    output.append(axis_prefix + " " + "".join(ticks))
    output.append(axis_prefix + " " + "".join(labels))
    return "\n".join(output)


def main():
    """Load the data and print the chart in its own terminal window."""
    if os.name == "nt":
        os.system("chcp 65001 >nul")  # Enable Unicode line characters.
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
        os.system(f"mode con: cols={max(100, MAX_GRAPH_WIDTH + 18)} lines={max(35, GRAPH_HEIGHT + 12)} >nul")

    try:
        dates, values = get_data()
        title = "Custom data" if USE_CUSTOM_DATA else f"Kraken | {SYMBOL} | {TIMEFRAME} | {PRICE_FIELD.upper()}"
        print(f"\n{title}")
        print(f"UTC dates: {dates[0]:%Y-%m-%d %H:%M} to {dates[-1]:%Y-%m-%d %H:%M}")
        print(f"Points: {len(values)} | First: {values[0]:,.2f} | Last: {values[-1]:,.2f}\n")
        print(make_chart(dates, values))
    except Exception as error:
        print(f"\nCould not draw chart: {error}")
    finally:
        if os.name == "nt":
            input("\nPress Enter to close this chart window...")


if __name__ == "__main__":
    # Start the same script in a NEW Windows console; flag prevents a loop.
    if os.name == "nt" and "--chart-window" not in sys.argv:
        subprocess.Popen(
            [sys.executable, str(Path(__file__).resolve()), "--chart-window"],
            creationflags=subprocess.CREATE_NEW_CONSOLE,
            cwd=str(Path(__file__).resolve().parent),
        )
    else:
        main()
