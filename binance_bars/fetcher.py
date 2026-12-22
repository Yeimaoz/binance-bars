"""Binance public-API one-minute klines + symbol listing.

Endpoints:
- Spot:    GET https://api.binance.com/api/v3/klines + /exchangeInfo
- Futures: GET https://fapi.binance.com/fapi/v1/klines + /exchangeInfo

Binance serves real UTC milliseconds and labels a bar by its opening minute.
Values are passed through unchanged. See docs/data-contract.md.
"""

from __future__ import annotations

import calendar
import logging
from datetime import date, datetime
from typing import Literal

import pandas as pd

from binance_bars.rate_limit import get_with_backoff

logger = logging.getLogger(__name__)

Market = Literal["spot", "futures"]

_BASE_URLS = {
    "spot": "https://api.binance.com",
    "futures": "https://fapi.binance.com",
}

_KLINES_PATH = {
    "spot": "/api/v3/klines",
    "futures": "/fapi/v1/klines",
}

_EXCHANGE_INFO_PATH = {
    "spot": "/api/v3/exchangeInfo",
    "futures": "/fapi/v1/exchangeInfo",
}

_KLINE_LIMIT = 1000  # max candles per request
_BAR_MS = 60_000
_DAY_MS = 86_400_000

_KLINE_DTYPES = {
    "open_time": "int64",
    "open": "float64",
    "high": "float64",
    "low": "float64",
    "close": "float64",
    "volume": "float64",
    "close_time": "int64",
}


def _utc_day(value: str | date, name: str) -> date:
    """Parse a `start` / `end` argument: a UTC calendar day, nothing finer."""
    if isinstance(value, str):
        return date.fromisoformat(value)
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    raise TypeError(f"{name} must be a YYYY-MM-DD str or a datetime.date, got {value!r}")


def _http_get(url: str, params: dict) -> dict | list:
    """GET with rate-limit handling + JSON parse."""
    resp = get_with_backoff(url, params)
    return resp.json()


def list_symbols(
    market: Market = "futures",
    quote: str | None = None,
    trading_only: bool = True,
) -> list[str]:
    """List symbols on a given market.

    Args:
        market: "spot" | "futures"
        quote: filter by quote asset (e.g. "USDT"). None = no filter.
        trading_only: keep only symbols with status="TRADING".
    """
    if market not in _BASE_URLS:
        raise ValueError(f"unknown market: {market!r}")
    url = _BASE_URLS[market] + _EXCHANGE_INFO_PATH[market]
    data = _http_get(url, {})
    out = []
    for s in data["symbols"]:
        if trading_only and s["status"] != "TRADING":
            continue
        if quote is not None and s["quoteAsset"] != quote:
            continue
        out.append(s["symbol"])
    return out


def fetch_klines(
    market: Market,
    symbol: str,
    *,
    start: str | date,
    end: str | date,
) -> pd.DataFrame:
    """Fetch one-minute klines for a range of UTC calendar days.

    Args:
        market: "spot" | "futures"
        symbol: e.g. "BTCUSDT"
        start: first UTC calendar day (`YYYY-MM-DD` str or `datetime.date`).
        end: last UTC calendar day, inclusive.

    Returns:
        DataFrame with columns open_time, open, high, low, close, volume,
        close_time, holding exactly the bars with
        `start 00:00 UTC <= open_time < (end + 1 day) 00:00 UTC`.
        open_time / close_time are int64 UTC milliseconds; the rest float64.
        An empty range returns a zero-row frame with the same columns and dtypes.

    Binance returns at most 1000 bars per request; the range is paged through.
    """
    if market not in _BASE_URLS:
        raise ValueError(f"unknown market: {market!r}")
    first, last = _utc_day(start, "start"), _utc_day(end, "end")
    if first > last:
        raise ValueError(f"start {first} is after end {last}")
    lo = calendar.timegm(first.timetuple()) * 1000
    hi = calendar.timegm(last.timetuple()) * 1000 + _DAY_MS

    url = _BASE_URLS[market] + _KLINES_PATH[market]
    all_rows: list = []
    next_start = lo
    while next_start < hi:
        rows = _http_get(url, {
            "symbol": symbol,
            "interval": "1m",
            "startTime": next_start,
            "endTime": hi - 1,
            "limit": _KLINE_LIMIT,
        })
        all_rows.extend(rows)
        if len(rows) < _KLINE_LIMIT:
            break
        next_start = int(rows[-1][0]) + _BAR_MS

    df = pd.DataFrame(all_rows, columns=[
        "open_time", "open", "high", "low", "close", "volume", "close_time",
        "_qav", "_ntrades", "_taker_base", "_taker_quote", "_ignore",
    ])
    df = df[list(_KLINE_DTYPES)].astype(_KLINE_DTYPES)
    return df[(df["open_time"] >= lo) & (df["open_time"] < hi)].reset_index(drop=True)
