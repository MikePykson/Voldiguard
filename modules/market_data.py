# Keep note this will also be used as a learning script with notes attached to everything
# So that I may better understand ccxt
from .calculation import validate_number
import pandas as pd
from datetime import datetime
import ccxt
from pathlib import Path
from .config import Config

filename = False

BASE_DIR = Path(__file__).resolve().parent.parent
CLEAN_DATA = BASE_DIR / "clean_data"
RAW_DATA = BASE_DIR / "raw_data"

# Exchange is the broker so kraken,alpaca ect
exchange = ccxt.kraken()
exchange.load_markets()

VALID_SYMBOLS = exchange.symbols
VALID_TIMEFRAMES = [i for i in exchange.timeframes]

# fetch_ohlcv is giving us the time open high low close and volume
#print(exchange.fetch_ohlcv("BTC/USD","1d",limit=30))
class MarketError(Exception):
    def __init__(self, problems):
        self.problems = list(problems)
        super().__init__("\n".join(self.problems))

def repeat_ohlcv_data():
    while True:
        c = input("Enter Coin: ")
        if c in VALID_SYMBOLS:
            break
    while True:
        t = input("Enter Timeframe: ")
        if t in VALID_TIMEFRAMES:
            break
    while True:
        try:
            x,l = validate_number(int(input("Enter Limit: ")))
            if x:
                break
        except ValueError:
            pass
    return ohlcv_data(c,t,int(l))

def ohlcv_data(coin,timeframe,limit,since=None):
    # Optional UTC timestamp (milliseconds). Existing 3-argument calls still work.
    if coin not in VALID_SYMBOLS:
        raise MarketError([f"Invalid symbol {coin}"])
    if timeframe not in VALID_TIMEFRAMES:
        raise MarketError([f"Invalid timeframe {timeframe}"])
    x, reason = validate_number(limit)
    if not x:
        raise MarketError([reason])

    return exchange.fetch_ohlcv(coin,timeframe,limit=limit,since=since)

def file_convert(data, output_name=None):
    # Optional filename avoids overwriting another feature's raw CSV.
    file = {"timestamp":[],"open":[],"high":[],"low":[],"close":[],"volume":[]}
    for raw in data:
        file["timestamp"].append(datetime.strftime(pd.to_datetime(raw[0],unit="ms",utc=True),"%Y-%m-%dT%H:%M:%SZ"))
        file["open"].append(raw[1])
        file["high"].append(raw[2])
        file["low"].append(raw[3])
        file["close"].append(raw[4])
        file["volume"].append(raw[5])

    RAW_DATA.mkdir(parents=True, exist_ok=True)
    if output_name is not None:
        # Write chart files inside raw_data/, never elsewhere.
        path = RAW_DATA / Path(output_name).name
    elif filename:
        path = RAW_DATA / input("Enter file name: ")
    else:
        path = RAW_DATA / "ohlcv.csv"

    df = pd.DataFrame(file)
    df.to_csv(path, index=False)

    return path

if __name__ == "__main__":
    try:
        ohlcv = ohlcv_data("BTC/USD", "1h", 30)
        Config(file_convert(ohlcv))
    except MarketError as error:
        print(error)