import ccxt
import mplfinance as mpf
from voldiguard.data import market_data, chart_data as mplfinance_data_converter

exchange = ccxt.kraken()

df = mplfinance_data_converter.convert(market_data.ohlcv_data("BTC/USD", "1m", 30))
print(df.tail())

mpf.plot(df,type="candle",)