from modules import calculation, market_data
from modules.config import Config
import numpy

def main():
    raw = market_data.file_convert(market_data.ohlcv_data("BTC/USD",
                                                          "5m",
                                                          60))
    clean = Config(raw).clean(True)

if __name__ == "__main__":
    main()