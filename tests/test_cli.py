from unittest.mock import patch

import pandas as pd
import pytest

from binance_bars.cli import main


def _klines_df():
    return pd.DataFrame({
        "open_time": pd.Series([1704067200000], dtype="int64"),
        "open": [100.0], "high": [110.0], "low": [95.0], "close": [105.0],
        "volume": [1234.5],
        "close_time": pd.Series([1704067259999], dtype="int64"),
    })


def test_cli_list_symbols_prints_one_per_line(capsys):
    with patch("binance_bars.cli.list_symbols", return_value=["BTCUSDT", "ETHUSDT"]) as ls:
        rc = main(["list-symbols", "--market", "futures", "--quote", "USDT"])

    assert rc == 0
    ls.assert_called_once_with(market="futures", quote="USDT", trading_only=True)
    assert capsys.readouterr().out.split() == ["BTCUSDT", "ETHUSDT"]


def test_cli_list_symbols_no_trading_only():
    with patch("binance_bars.cli.list_symbols", return_value=[]) as ls:
        main(["list-symbols", "--no-trading-only"])

    ls.assert_called_once_with(market="futures", quote=None, trading_only=False)


def test_cli_fetch_writes_parquet(tmp_path):
    out = tmp_path / "BTC.parquet"
    with patch("binance_bars.cli.fetch_klines", return_value=_klines_df()) as fk:
        rc = main(["fetch", "--market", "futures", "--symbol", "BTCUSDT",
                   "--start", "2024-01-01", "--end", "2024-01-02",
                   "--output", str(out), "--mode", "overwrite"])

    assert rc == 0
    fk.assert_called_once_with(market="futures", symbol="BTCUSDT",
                               start="2024-01-01", end="2024-01-02")
    assert pd.read_parquet(out)["open_time"].tolist() == [1704067200000]


def test_cli_fetch_requires_both_dates(tmp_path):
    with pytest.raises(SystemExit):
        main(["fetch", "--market", "futures", "--symbol", "BTCUSDT",
              "--start", "2024-01-01", "--output", str(tmp_path / "x.parquet")])


def test_cli_no_subcommand_exits_nonzero():
    with pytest.raises(SystemExit):
        main([])
