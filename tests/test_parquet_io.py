from pathlib import Path

import pandas as pd
import pytest

from binance_bars.parquet_io import Mode, read_last_open_time, write_parquet


def _bars(rows):
    """Bar frame as fetch_klines returns it. rows = list of (open_time_ms, close)."""
    return pd.DataFrame({
        "open_time": pd.Series([r[0] for r in rows], dtype="int64"),
        "open": [r[1] for r in rows],
        "high": [r[1] for r in rows],
        "low": [r[1] for r in rows],
        "close": [r[1] for r in rows],
        "volume": [100.0] * len(rows),
        "close_time": pd.Series([r[0] + 59_999 for r in rows], dtype="int64"),
    })


def test_append_dedups_and_sorts_by_open_time(tmp_path):
    path = tmp_path / "bars.parquet"
    write_parquet(_bars([(0, 100.0), (120_000, 102.0)]), path, mode=Mode.OVERWRITE)
    write_parquet(_bars([(60_000, 101.0), (120_000, 102.5)]), path, mode=Mode.APPEND)

    out = pd.read_parquet(path)
    assert out["open_time"].tolist() == [0, 60_000, 120_000]
    assert out["close"].tolist() == [100.0, 101.0, 102.5]  # the later write wins


def test_append_creates_the_file_when_missing(tmp_path):
    path = tmp_path / "bars.parquet"
    write_parquet(_bars([(0, 100.0)]), path, mode=Mode.APPEND)
    assert pd.read_parquet(path)["open_time"].tolist() == [0]


def test_append_refuses_a_frame_without_open_time(tmp_path):
    path = tmp_path / "other.parquet"
    other = pd.DataFrame({"symbol": ["BTCUSDT"], "close": [1.0]})
    with pytest.raises(ValueError, match="bar frames only"):
        write_parquet(other, path, mode=Mode.APPEND)
    assert not path.exists()


def test_append_refuses_a_file_with_other_columns(tmp_path):
    path = tmp_path / "bars.parquet"
    stored = _bars([(0, 100.0)]).drop(columns="close_time")
    write_parquet(stored, path, mode=Mode.OVERWRITE)

    with pytest.raises(ValueError, match="cannot append"):
        write_parquet(_bars([(60_000, 101.0)]), path, mode=Mode.APPEND)

    pd.testing.assert_frame_equal(pd.read_parquet(path), stored)


def test_skip_leaves_an_existing_file_alone(tmp_path):
    path = tmp_path / "bars.parquet"
    write_parquet(_bars([(0, 100.0)]), path, mode=Mode.OVERWRITE)
    write_parquet(_bars([(60_000, 999.0)]), path, mode=Mode.SKIP)
    assert pd.read_parquet(path)["close"].tolist() == [100.0]


def test_overwrite_with_an_empty_frame_keeps_the_existing_file(tmp_path):
    """An empty fetch must not wipe stored bars."""
    path = tmp_path / "bars.parquet"
    original = _bars([(0, 100.0), (60_000, 101.0)])
    write_parquet(original, path, mode=Mode.OVERWRITE)

    write_parquet(pd.DataFrame(columns=original.columns), path, mode=Mode.OVERWRITE)

    assert len(pd.read_parquet(path)) == 2


def test_append_with_an_empty_frame_does_not_touch_the_file(tmp_path):
    path = tmp_path / "bars.parquet"
    original = _bars([(0, 100.0)])
    write_parquet(original, path, mode=Mode.OVERWRITE)
    mtime_before = path.stat().st_mtime

    write_parquet(pd.DataFrame(columns=original.columns), path, mode=Mode.APPEND)

    assert len(pd.read_parquet(path)) == 1
    assert path.stat().st_mtime == mtime_before


def test_a_crash_mid_write_leaves_the_stored_file_intact(tmp_path, monkeypatch):
    """Writes stage to a .tmp file and rename; a crash before the rename changes nothing."""
    path = tmp_path / "bars.parquet"
    write_parquet(_bars([(0, 10.0)]), path, mode=Mode.OVERWRITE)

    def crashing_to_parquet(self, *args, **kwargs):
        if args and str(args[0]).endswith(".tmp"):
            Path(args[0]).write_bytes(b"PARTIAL_GARBAGE")
        raise OSError("simulated crash")

    with monkeypatch.context() as m:
        m.setattr(pd.DataFrame, "to_parquet", crashing_to_parquet)
        with pytest.raises(OSError):
            write_parquet(_bars([(60_000, 11.0)]), path, mode=Mode.APPEND)

    assert read_last_open_time(path) == 0


def test_read_last_open_time(tmp_path):
    path = tmp_path / "bars.parquet"
    write_parquet(_bars([(0, 100.0), (180_000, 103.0)]), path, mode=Mode.OVERWRITE)
    assert read_last_open_time(path) == 180_000


def test_read_last_open_time_missing_file(tmp_path):
    assert read_last_open_time(tmp_path / "nope.parquet") is None


def test_read_last_open_time_empty_file(tmp_path):
    path = tmp_path / "empty.parquet"
    pd.DataFrame({"open_time": pd.Series([], dtype="int64")}).to_parquet(path, index=False)
    assert read_last_open_time(path) is None
