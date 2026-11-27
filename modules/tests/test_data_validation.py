"""Unit tests for Voldiguard's modules/data_validation.py.

Tests use temporary CSV files, so they never change your actual data/raw or data/clean
folders. Run: python -m pytest modules/tests/test_data_validation.py -v
"""

from pathlib import Path

import pandas as pd
import pytest

from modules import data_validation as dv


COLUMNS = ["timestamp", "open", "high", "low", "close", "volume"]


def candle(timestamp="2026-01-01T12:00:00Z", **changes):
    """A valid OHLCV row. Override fields to test a specific problem."""
    row = {
        "timestamp": timestamp,
        "open": 100,
        "high": 110,
        "low": 90,
        "close": 105,
        "volume": 2,
    }
    row.update(changes)
    return row


@pytest.fixture
def write_csv(tmp_path):
    """Return a function that writes test candles to a temporary CSV."""
    def write(rows, name="candles.csv", columns=None):
        path = tmp_path / name
        pd.DataFrame(rows, columns=columns or COLUMNS).to_csv(path, index=False)
        return path

    return write


@pytest.fixture
def clean_folder(tmp_path, monkeypatch):
    """Redirect cleaning output so tests cannot overwrite real project files."""
    folder = tmp_path / "clean"
    monkeypatch.setattr(dv, "CLEAN_DATA", folder)
    return folder


# ---------------------------------------------------------------------------
# 1. Helper functions: number_check and time_check
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("value,allow_zero", [
    (1, False), ("1.5", False), (0.01, False), (0, True), ("0", True)
])
def test_number_check_accepts_valid_values(value, allow_zero):
    assert dv.number_check(value, allow_zero)[0] is True


@pytest.mark.parametrize("value,allow_zero", [
    (0, False), (-1, False), (-1, True),
    ("invalid", False), (None, False),
    (float("nan"), False), (float("inf"), False),
    (float("-inf"), False)
])
def test_number_check_rejects_invalid_values(value, allow_zero):
    valid, reason = dv.number_check(value, allow_zero)
    assert valid is False
    assert isinstance(reason, str) and reason


@pytest.mark.parametrize("timestamp", [
    "2026-01-01T00:00:00Z",
    "2026-12-31T23:59:59Z",
    "2024-02-29T12:34:56Z",  # Leap day
])
def test_time_check_accepts_valid_utc_timestamps(timestamp):
    assert dv.time_check(timestamp) == (True, None)


@pytest.mark.parametrize("timestamp", [
    None, 123, "", "not a date",
    "2026-02-30T00:00:00Z",  # Impossible date
    "2026-01-01 00:00:00",
    "2026-01-01T00:00:00+00:00",  # Different format from schema
    "2026-01-01T00:00:00Z ",
])
def test_time_check_rejects_invalid_timestamps(timestamp):
    valid, reason = dv.time_check(timestamp)
    assert valid is False
    assert isinstance(reason, str) and reason


# ---------------------------------------------------------------------------
# 2. Reading CSV files and checking the required columns
# ---------------------------------------------------------------------------

def test_valid_csv_has_no_errors(write_csv):
    path = write_csv([candle(), candle("2026-01-01T12:01:00Z")])
    validator = dv.Config(path)
    assert validator.errors == []
    assert len(validator.file) == 2


def test_missing_csv_raises_config_error(tmp_path):
    with pytest.raises(dv.ConfigError, match="not found"):
        dv.Config(tmp_path / "nonexistent.csv")


def test_empty_csv_raises_config_error(tmp_path):
    path = tmp_path / "empty.csv"
    path.write_text("", encoding="utf-8")
    with pytest.raises(dv.ConfigError, match="empty"):
        dv.Config(path)


def test_headers_only_csv_raises_config_error(write_csv):
    path = write_csv([])
    with pytest.raises(dv.ConfigError, match="only headers"):
        dv.Config(path)


@pytest.mark.parametrize("missing", COLUMNS)
def test_missing_required_column_raises_config_error(write_csv, missing):
    columns = [column for column in COLUMNS if column != missing]
    path = write_csv([candle()], columns=columns)
    with pytest.raises(dv.ConfigError, match="missing column"):
        dv.Config(path)


def test_extra_column_raises_config_error(write_csv):
    row = candle(extra_field=42)
    path = write_csv([row], columns=COLUMNS + ["extra_field"])
    with pytest.raises(dv.ConfigError, match="unknown column"):
        dv.Config(path)


# ---------------------------------------------------------------------------
# 3. Invalid OHLCV rows (recorded as errors rather than raising exceptions)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("field,value", [
    ("open", 0), ("high", -1), ("low", "bad"),
    ("close", "inf"), ("volume", -1), ("volume", "bad"),
])
def test_invalid_numeric_row_is_flagged(write_csv, field, value):
    path = write_csv([candle(**{field: value})])
    validator = dv.Config(path)
    assert any(e["index"] == 0 for e in validator.errors)


def test_missing_cell_is_flagged(write_csv):
    path = write_csv([candle(close=None)])
    validator = dv.Config(path)
    assert any("Missing info" in e["error"] for e in validator.errors)


def test_zero_volume_is_accepted(write_csv):
    path = write_csv([candle(volume=0)])
    assert dv.Config(path).errors == []


@pytest.mark.parametrize("changes", [
    {"high": 80},     # High below open / close
    {"low": 107},     # Low above open / close
    {"high": 90, "low": 110},  # High below low
])
def test_invalid_candle_price_relationship_is_flagged(write_csv, changes):
    path = write_csv([candle(**changes)])
    validator = dv.Config(path)
    assert any("High/low" in e["error"] for e in validator.errors)


def test_high_low_can_equal_open_close(write_csv):
    path = write_csv([candle(open=100, high=110, low=100, close=110)])
    assert dv.Config(path).errors == []


def test_timestamp_going_backwards_is_flagged(write_csv):
    rows = [candle("2026-01-01T12:02:00Z"), candle("2026-01-01T12:01:00Z")]
    validator = dv.Config(write_csv(rows))
    assert any(e["index"] == 1 and "backwards" in e["error"]
               for e in validator.errors)


def test_duplicate_timestamp_is_flagged(write_csv):
    rows = [candle(), candle()]
    validator = dv.Config(write_csv(rows))
    assert any(e["index"] == 1 and "Duplicate" in e["error"]
               for e in validator.errors)


def test_invalid_timestamp_is_flagged(write_csv):
    validator = dv.Config(write_csv([candle("bad timestamp")]))
    assert any("Timestamp" in e["error"] for e in validator.errors)


# ---------------------------------------------------------------------------
# 4. Cleaning and saving data
# ---------------------------------------------------------------------------

def test_clean_returns_numeric_datetime_dataframe(write_csv, clean_folder):
    rows = [candle("2026-01-01T12:00:00Z", open="100", volume="2")]
    path = write_csv(rows)
    validator = dv.Config(path)
    cleaned = validator.clean()

    assert len(cleaned) == 1
    assert pd.api.types.is_datetime64_any_dtype(cleaned["timestamp"])
    assert pd.api.types.is_numeric_dtype(cleaned["open"])
    assert (clean_folder / "clean_candles.csv").exists()
    assert list(cleaned.columns) == COLUMNS


def test_clean_removes_bad_rows_and_writes_error_report(write_csv, clean_folder):
    path = write_csv([
        candle("2026-01-01T12:00:00Z"),
        candle("2026-01-01T12:01:00Z", close=-5),
        candle("2026-01-01T12:02:00Z"),
    ])
    validator = dv.Config(path)
    cleaned = validator.clean()

    assert len(cleaned) == 2
    assert list(cleaned["timestamp"].dt.minute) == [0, 2]
    errors_file = clean_folder / "errors_candles.csv.txt"
    assert errors_file.exists()
    assert "Row 1" in errors_file.read_text(encoding="utf-8")


def test_clean_keeps_original_dataframe_unchanged(write_csv, clean_folder):
    path = write_csv([candle()])
    validator = dv.Config(path)
    original = validator.file.copy(deep=True)
    validator.clean()
    pd.testing.assert_frame_equal(validator.file, original)


def test_clean_record_option_prints_summary(write_csv, clean_folder, capsys):
    validator = dv.Config(write_csv([candle()]))
    validator.clean(record=True)
    output = capsys.readouterr().out
    assert "Total rows: 1" in output
    assert "Accepted rows: 1" in output
    assert "Rejected rows: 0" in output


def test_clean_uses_only_source_basename(write_csv, clean_folder):
    path = write_csv([candle()], name="test_candles.csv")
    validator = dv.Config(path)
    validator.clean()
    assert (clean_folder / "clean_test_candles.csv").exists()
