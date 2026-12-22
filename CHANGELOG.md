# Changelog

## 0.3.0

The package now does one thing: one-minute bars, plus the symbol listing
needed to ask for them.

### Changed

- **Breaking:** `fetch_klines(market, symbol, *, start, end)`. `start` and
  `end` are required UTC calendar days, both inclusive (`YYYY-MM-DD` str or
  `datetime.date`). A `datetime`, an epoch integer or a missing bound is
  rejected. The frame holds exactly the bars with
  `start 00:00 UTC <= open_time < (end + 1 day) 00:00 UTC`.
- **Breaking:** `write_parquet` in `Mode.APPEND` merges on `open_time` only
  and raises `ValueError` for a frame without it, or when the existing file's
  columns differ from the incoming frame.
- An empty range returns a frame with typed columns.
- `list_symbols` raises on a malformed exchange response instead of
  returning an empty list.

### Removed

- **Breaking:** the `interval` argument of `fetch_klines` and the CLI
  `--interval` option. Bars are always one minute.
- **Breaking:** `fetch_funding_rate`, `fetch_open_interest`, `fetch_basis`
  and the CLI commands `funding-rate`, `open-interest`, `basis`. Call the
  Binance endpoints directly, or pin `v0.2.0`.
- **Breaking:** `fetch_aggtrades`, its helpers and the CLI `fetch-aggtrades`.
  The downloader lives in
  [`binance-aggtrades`](https://github.com/Yeimaoz/binance-aggtrades).
- **Breaking:** the `time_col` argument of `write_parquet` and
  `read_last_open_time`, and `parquet_io.PRIMARY_KEYS`.

### Added

- `docs/data-contract.md`.
