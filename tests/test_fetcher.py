from datetime import date, datetime
from unittest.mock import MagicMock, patch

import httpx
import pytest

from binance_bars.fetcher import _KLINE_LIMIT, fetch_klines, list_symbols

DAY = 1704067200000  # 2024-01-01 00:00 UTC
MIN = 60_000
COLUMNS = ["open_time", "open", "high", "low", "close", "volume", "close_time"]


def _resp(payload) -> MagicMock:
    m = MagicMock(spec=httpx.Response)
    m.status_code = 200
    m.headers = {}
    m.json.return_value = payload
    return m


def _row(open_ms: int) -> list:
    """Binance kline raw row (12 fields, numbers as strings)."""
    return [open_ms, "100.0", "110.0", "95.0", "105.0", "1234.5", open_ms + MIN - 1,
            "129500.0", 10, "617.0", "64750.0", "0"]


def _serve(open_times):
    """A fake klines endpoint holding bars at `open_times`."""
    def get(url, params):
        hit = [t for t in open_times if params["startTime"] <= t <= params["endTime"]]
        return _resp([_row(t) for t in hit[:params["limit"]]])
    return get


def _fetch(open_times, **kwargs):
    args = {"market": "futures", "symbol": "BTCUSDT",
            "start": "2024-01-01", "end": "2024-01-01"}
    args.update(kwargs)
    with patch("binance_bars.rate_limit.httpx.Client.get",
               side_effect=_serve(open_times)) as g:
        return fetch_klines(**args), g


def test_fetch_klines_returns_typed_bar_frame():
    df, _ = _fetch([DAY, DAY + MIN])

    assert list(df.columns) == COLUMNS
    assert df["open_time"].tolist() == [DAY, DAY + MIN]
    assert df["close_time"].tolist() == [DAY + MIN - 1, DAY + 2 * MIN - 1]
    assert df["close"].tolist() == [105.0, 105.0]
    assert [str(t) for t in df.dtypes] == ["int64"] + ["float64"] * 5 + ["int64"]


def test_fetch_klines_returns_exactly_the_requested_utc_days():
    stored = [DAY - MIN, DAY, DAY + 86_400_000 - MIN, DAY + 86_400_000]

    df, _ = _fetch(stored)

    assert df["open_time"].tolist() == [DAY, DAY + 86_400_000 - MIN]


def test_fetch_klines_asks_for_one_minute_bars_of_the_whole_range():
    _, g = _fetch([], end="2024-01-02")

    params = g.call_args.kwargs["params"]
    assert params["interval"] == "1m"
    assert params["startTime"] == DAY
    assert params["endTime"] == DAY + 2 * 86_400_000 - 1


def test_fetch_klines_pages_through_a_full_day():
    stored = [DAY + i * MIN for i in range(1440)]

    df, g = _fetch(stored)

    assert df["open_time"].tolist() == stored
    assert g.call_count == 2
    assert g.call_args_list[1].kwargs["params"]["startTime"] == DAY + _KLINE_LIMIT * MIN


def test_fetch_klines_stops_when_a_full_page_ends_the_range():
    stored = [DAY + 86_400_000 - (_KLINE_LIMIT - i) * MIN for i in range(_KLINE_LIMIT)]

    df, g = _fetch(stored)

    assert len(df) == _KLINE_LIMIT
    assert g.call_count == 1


def test_fetch_klines_empty_range_returns_typed_empty_frame():
    df, _ = _fetch([])

    assert len(df) == 0
    assert list(df.columns) == COLUMNS
    assert str(df["open_time"].dtype) == "int64"
    assert str(df["close"].dtype) == "float64"


def test_fetch_klines_accepts_date_objects():
    df, _ = _fetch([DAY], start=date(2024, 1, 1), end=date(2024, 1, 1))
    assert len(df) == 1


def test_fetch_klines_rejects_a_datetime():
    with pytest.raises(TypeError):
        _fetch([], start=datetime(2024, 1, 1))


def test_fetch_klines_rejects_epoch_milliseconds():
    with pytest.raises(TypeError):
        _fetch([], start=DAY)


def test_fetch_klines_rejects_a_malformed_date():
    with pytest.raises(ValueError):
        _fetch([], start="2024/01/01")


def test_fetch_klines_rejects_start_after_end():
    with pytest.raises(ValueError, match="after end"):
        _fetch([], start="2024-01-02", end="2024-01-01")


def test_fetch_klines_requires_both_dates():
    with pytest.raises(TypeError):
        fetch_klines(market="futures", symbol="BTCUSDT", start="2024-01-01")


def test_fetch_klines_spot_uses_spot_endpoint():
    _, g = _fetch([], market="spot")
    assert "api.binance.com/api/v3/klines" in g.call_args.args[0]


def test_fetch_klines_futures_uses_futures_endpoint():
    _, g = _fetch([])
    assert "fapi.binance.com/fapi/v1/klines" in g.call_args.args[0]


def test_fetch_klines_unknown_market_raises():
    with pytest.raises(ValueError, match="unknown market"):
        _fetch([], market="options")


def test_fetch_klines_propagates_http_errors():
    bad = MagicMock(spec=httpx.Response)
    bad.status_code = 400
    bad.headers = {}
    bad.raise_for_status.side_effect = httpx.HTTPStatusError(
        "400", request=MagicMock(), response=bad)
    with patch("binance_bars.rate_limit.httpx.Client.get", return_value=bad), \
         pytest.raises(httpx.HTTPStatusError):
        fetch_klines(market="futures", symbol="NOPE", start="2024-01-01",
                     end="2024-01-01")


_INFO = {"symbols": [
    {"symbol": "BTCUSDT", "status": "TRADING", "quoteAsset": "USDT"},
    {"symbol": "ETHUSDC", "status": "TRADING", "quoteAsset": "USDC"},
    {"symbol": "OLDUSDT", "status": "BREAK", "quoteAsset": "USDT"},
]}


def _list(**kwargs):
    with patch("binance_bars.rate_limit.httpx.Client.get", return_value=_resp(_INFO)) as g:
        return list_symbols(**kwargs), g


def test_list_symbols_keeps_trading_symbols_by_default():
    syms, g = _list(market="futures")
    assert syms == ["BTCUSDT", "ETHUSDC"]
    assert "fapi.binance.com/fapi/v1/exchangeInfo" in g.call_args.args[0]


def test_list_symbols_filters_by_quote():
    syms, _ = _list(market="spot", quote="USDT")
    assert syms == ["BTCUSDT"]


def test_list_symbols_can_include_non_trading():
    syms, _ = _list(market="futures", trading_only=False)
    assert syms == ["BTCUSDT", "ETHUSDC", "OLDUSDT"]


def test_list_symbols_unknown_market_raises():
    with pytest.raises(ValueError, match="unknown market"):
        list_symbols(market="options")
