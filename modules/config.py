import math
from pathlib import Path
from datetime import datetime
import numpy as np
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
RAW_DATA = BASE_DIR / "raw_data"
CLEAN_DATA = BASE_DIR / "clean_data"

TIME_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
PRICE_COLS = ["open", "high", "low", "close"]
SCHEMA = [
    "timestamp",
    "open",
    "high",
    "low",
    "close",
    "volume",
]

class ConfigError(Exception):
    def __init__(self, problems):
        self.problems = list(problems)
        super().__init__("\n".join(self.problems))

class Config:
    def __init__(self, file):
        self.filename = Path(file).name

        ## ----- Validate that its a proper file ----- ##

        try:
            self.file = pd.read_csv(file)
        except FileNotFoundError as error:
            raise ConfigError([f"File was not found {self.filename}\n {error}"])
        except pd.errors.EmptyDataError:
            raise ConfigError([f"File was empty {self.filename}"])

        if len(self.file) == 0:
            raise ConfigError([f"File contained only headers"])

        self.errors = []
        self.validate()

    def validate(self):

        ## ----- Check the columns have the correct names ----- ##
        missing_columns = []

        for title in self.file:
            if title not in SCHEMA:
                missing_columns.append(f"File has unknown column {title}")
        for schema_title in SCHEMA:
            if schema_title not in self.file.columns:
                missing_columns.append(f"File is missing column {schema_title}")

        if missing_columns:
            raise ConfigError(missing_columns)

        ## ----- Check for no missing information ----- ##
        missing = list(zip(*np.where(pd.isnull(self.file))))
        for i in missing:
            self.errors.append({"index": i[0],"error": f"Missing info at column: {self.file.columns[i[1]]}"})

        ## ----- Check individual data ----- ##
        invalid_rows = {error["index"] for error in self.errors}
        last_good_timestamp = None

        for index in range(len(self.file)):
            if index not in invalid_rows:
                timestamp = self.file.loc[index,"timestamp"]
                open_price = pd.to_numeric(self.file.loc[index,"open"],errors="coerce")
                high = pd.to_numeric(self.file.loc[index,"high"],errors="coerce")
                low = pd.to_numeric(self.file.loc[index,"low"],errors="coerce")
                close = pd.to_numeric(self.file.loc[index,"close"],errors="coerce")
                volume = pd.to_numeric(self.file.loc[index,"volume"],errors="coerce")

                row_ok = True

                ## ------ Now we need to check if any of the next timestamps are ahead ----- ##

                timestamp_ok, reason = time_check(timestamp)

                if last_good_timestamp is not None:
                    if timestamp_ok:
                        if last_good_timestamp > timestamp:
                            self.errors.append({"index": index, "error": "Timestamp goes backwards"})
                            row_ok = False

                if not timestamp_ok:
                    self.errors.append({"index": index,"error": reason})
                    row_ok = False

                prices_ok = True
                for name, value in [("open", open_price), ("high", high), ("low", low), ("close", close)]:
                    valid, reason = number_check(value)
                    if not valid:
                        prices_ok = False
                        self.errors.append({"index": index, "error": f"{name}: {reason}"})
                        row_ok = False

                valid, reason = number_check(volume, allow_zero=True)
                if not valid:
                    self.errors.append({"index": index, "error": f"volume: {reason}"})
                    row_ok = False

                ## ------ high must be the top of the candle, low must be the bottom ----- ##
                if prices_ok and (high < low or high < max(open_price, close) or low > min(open_price, close)):
                    self.errors.append({"index": index, "error": "High/low don't match open/close"})
                    row_ok = False

                if row_ok:
                    last_good_timestamp = timestamp

        ## ----- Check for duplicate timestamps (only among rows that are still valid) ----- ##
        bad_rows = {e["index"] for e in self.errors}
        good = self.file[~self.file.index.isin(bad_rows)]

        dupes = good.index[good["timestamp"].duplicated(keep="first")]
        for index in dupes:
            self.errors.append({"index": index, "error": "Duplicate timestamp"})

    def clean(self,record=False):
        bad_rows = {e["index"] for e in self.errors}

        df = self.file.drop(index=list(bad_rows)).copy()

        df["timestamp"] = pd.to_datetime(df["timestamp"], format=TIME_FORMAT)
        cols = PRICE_COLS + ["volume"]
        df[cols] = df[cols].apply(pd.to_numeric)
        df = df.sort_values("timestamp").reset_index(drop=True)

        CLEAN_DATA.mkdir(exist_ok=True)
        df.to_csv(CLEAN_DATA / f"clean_{self.filename}", index=False, date_format=TIME_FORMAT)

        if len(self.errors) != 0:
            lines = [f"Row {e['index']}: {e.get('errors', e.get('error'))}" for e in self.errors]
            (CLEAN_DATA / f"errors_{self.filename}.txt").write_text("\n".join(lines))
        else:
            lines = []

        if record:
            print(f"Source {self.filename}\n"
                  f"Total rows: {len(self.file)}\n"
                  f"Accepted rows: {len(df)}\n"
                  f"Rejected rows: {len(bad_rows)}\n"
                  f"\n"
                  f"{"\n".join(lines)}")
        return df

## ------- Helper functions ------- ##
def number_check(x, allow_zero=False):
    try:
        x = float(x)
    except (ValueError, TypeError):
        return False, "Invalid Instance"
    if not math.isfinite(x):
        return False, "Invalid Number"
    if allow_zero:
        valid = x >= 0
    else:
        valid = x > 0
    if valid:
        return True, None
    return False, "Invalid Number"

def time_check(data_time):
    if not isinstance(data_time,str):
        return False, "Invalid Instance"
    try:
        date = datetime.strptime(data_time, "%Y-%m-%dT%H:%M:%SZ")
        if date.strftime("%Y-%m-%dT%H:%M:%SZ") == data_time:
            return True, None
        else:
            return False, "Invalid Format"
    except ValueError:
        return False, "Invalid Timestamp"

if __name__ == "__main__":
    Config(RAW_DATA / "ohlcv2_test.csv").clean(True)