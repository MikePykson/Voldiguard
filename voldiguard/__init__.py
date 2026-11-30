"""Voldiguard voldiguard. Public name aliases preserve existing class definitions."""

def __getattr__(name):
    if name == "PaperAccount":
        from .paper_account import Account
        return Account
    if name == "OhlcvValidator":
        from .data_validation import Config
        return Config
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
