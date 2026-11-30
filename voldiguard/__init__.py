"""Voldiguard voldiguard. Public name aliases preserve existing class definitions."""

def __getattr__(name):
    if name == "PaperAccount":
        from voldiguard.trading.account import Account
        return Account
    if name == "OhlcvValidator":
        from voldiguard.data.ohlcv_validator import Config
        return Config
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
