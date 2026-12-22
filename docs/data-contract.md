# Data contract

What Binance hands back, what this package changes, and what you can rely on
in the output.

## Summary

| | Binance (`/klines`, `interval=1m`) | This package |
|---|---|---|
| Timestamps | milliseconds since the epoch, real UTC | **unchanged** |
| Bar label | the minute the bar opens in | **unchanged** (`open_time`) |
| Prices, volumes | numbers written as strings | same values as float64 |
| Rows | as served | **unchanged**: no aggregation, resampling, filling or dedup. `fetch_klines` returns the rows of the UTC days asked for |
| Columns | 12 positional fields | 7 named columns; the other five are dropped |
| Range | `startTime` / `endTime` in milliseconds, 1000 bars per request | **UTC calendar days**, paged through |

No value is altered. The package only selects, names and types.

## What Binance returns

Checked against the live API for the 2024-01-01 UTC day, `BTCUSDT`, spot and
USD-M futures:

- One row per minute: 1440 rows for the day, `open_time` from `00:00` to
  `23:59` UTC in steps of 60 000 ms.
- `close_time` is `open_time + 59 999`, the last millisecond of the bar.
- Each row has 12 fields: open time, open, high, low, close, volume, close
  time, quote-asset volume, number of trades, taker-buy base volume, taker-buy
  quote volume, and an unused field.
- A minute with no data at Binance (for example during an exchange outage) is
  simply absent. The package does not fill it.
- If the range reaches the current minute, the bar that is still forming is
  served too, with the values so far.

## What the package changes

1. **Columns.** The first seven fields are kept and named `open_time`,
   `open`, `high`, `low`, `close`, `volume`, `close_time`. The remaining five
   are dropped.
2. **Dtypes.** Prices and volume become float64; the two times are int64.
3. **Bar range.** `fetch_klines(start, end)` takes UTC calendar days, both
   inclusive, and returns exactly the bars with
   `start 00:00 UTC <= open_time < (end + 1 day) 00:00 UTC`.
4. **Timeframe.** Always one minute. No other timeframe is requested or
   built.

`write_parquet` is a separate step and does change rows: `Mode.APPEND` merges
with the existing file, keeps the last row per `open_time` and sorts by it.
It raises `ValueError` if the frame has no `open_time` or the existing file's
columns differ from the incoming frame.

## Output contract

### `fetch_klines(market, symbol, *, start, end)` → `DataFrame`

| Column | dtype | Meaning | Source |
|---|---|---|---|
| `open_time` | int64 | **start** of the one-minute bar: milliseconds since the epoch, real UTC | field 0, unchanged |
| `open` / `high` / `low` / `close` | float64 | OHLC | fields 1–4 |
| `volume` | float64 | base-asset volume | field 5 |
| `close_time` | int64 | last millisecond of the bar | field 6, unchanged |

A bar holds the trades of `[open_time, open_time + 1 minute)`.

An empty range returns a zero-row frame with the same columns and dtypes.

Errors raise: an unknown market, a malformed or reversed date range, and any
HTTP error from Binance (an unknown symbol is HTTP 400). HTTP 429 is retried
once after `Retry-After`.

## Shared with `shioaji-bars`

Six bar columns have the same name, type and meaning in both packages:

| Column | Both packages |
|---|---|
| `open_time` | int64 milliseconds since the epoch, real UTC, start of the bar |
| `open` / `high` / `low` / `close` | float |
| `volume` | same name; the unit is each market's own |

Everything else is market-specific and not aligned: `close_time` exists only
here, `amount` only there.

## Reading the output

```python
import pandas as pd

opened = pd.to_datetime(df["open_time"], unit="ms", utc=True)
```
