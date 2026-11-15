import pandas as pd

def convert(data,remove_first=False):
    df = pd.DataFrame(data, columns=["timestamp", "open", "high", "low", "close", "volume"])
    df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms", utc=True)
    if remove_first:
        df = df.set_index("timestamp").iloc[:-1]
    else:
        df = df.set_index("timestamp")
    return df