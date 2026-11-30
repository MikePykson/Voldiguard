"""Convert OHLCV responses to CSV files."""
import pandas as pd
from datetime import datetime
from pathlib import Path
from voldiguard.config import RAW_DATA

filename = False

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
