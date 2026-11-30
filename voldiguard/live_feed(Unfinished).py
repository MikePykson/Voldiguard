import ccxt
import pandas as pd
import mplfinance as mpf
from voldiguard import market_data, mplfinance_data_converter

exchange = ccxt.kraken()

df = mplfinance_data_converter.convert(market_data.ohlcv_data("BTC/USD","1m",30))
print(df.tail())

mpf.plot(df,type="candle",)