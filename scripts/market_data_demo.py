"""Original market_data.py standalone example."""
from voldiguard.data.market_data import closed_candles, MarketError
from voldiguard.data.csv_io import file_convert

if __name__ == "__main__":
    try:
        ohlcv = closed_candles("BTC/USD","1m",15)
        file_convert(ohlcv,"closed_candle_date")
    except MarketError as error:
        print(error)
