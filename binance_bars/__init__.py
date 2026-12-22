"""binance-bars: public one-minute OHLCV bars for Binance Spot + USD-M Futures."""

from importlib.metadata import PackageNotFoundError, version

from binance_bars.fetcher import fetch_klines, list_symbols
from binance_bars.parquet_io import Mode, read_last_open_time, write_parquet
from binance_bars.rate_limit import IpBannedError, RateLimitedError

try:
    __version__ = version("binance-bars")
except PackageNotFoundError:  # package not installed (e.g. running from source tree)
    __version__ = "0.0.0+dev"

__all__ = [
    "fetch_klines",
    "list_symbols",
    "Mode",
    "read_last_open_time",
    "write_parquet",
    "IpBannedError",
    "RateLimitedError",
]
