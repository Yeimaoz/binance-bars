---
name: binance-bars
description: |
  Use when fetching Binance Spot / USD-M Futures historical 1-min OHLCV bars
  from the public API into parquet. No API key. Covers fetch_klines /
  list_symbols usage, the UTC-day range, the output schema, incremental
  append, and rate-limit errors. NOT for other timeframes, funding / open
  interest / basis, aggTrades (use binance-aggtrades), order book data (use
  binance-depth), live streams or order placement.
  抓幣安現貨 / U 本位合約歷史 1 分 K 或列商品落 parquet 時使用；不需金鑰。
---

# binance-bars usage

`binance-bars` is a thin fetcher over the Binance public REST API that pulls
historical one-minute bars into parquet. CLI + Python lib, dual API.

## A. When to use / when not

**Use it for:**

- Historical 1-min OHLCV bars for a Binance spot or USD-M futures symbol →
  parquet.
- Listing symbols.

**Do NOT use it when:**

- You need 5m / 1h / daily bars. `fetch_klines` returns **1-min** bars only
  and the package builds no other timeframe: build them downstream.
- You need funding rate, open interest or basis. Call the Binance endpoints
  directly.
- You need aggTrades (`binance-aggtrades`) or order-book data
  (`binance-depth`).
- You need live streams or order placement.

## B. Install

```bash
pip install "binance-bars @ git+https://github.com/Yeimaoz/binance-bars.git@v0.3.0"
```

Runtime deps: `httpx`, `pandas`, `pyarrow`.

## C. Fetch bars / list symbols

```python
from binance_bars import fetch_klines, list_symbols

symbols = list_symbols(market="futures", quote="USDT")

# start / end are UTC days, both inclusive, both required
df = fetch_klines(market="futures", symbol="BTCUSDT",
                  start="2024-12-01", end="2024-12-31")
```

CLI equivalents:

```bash
python -m binance_bars list-symbols --market futures --quote USDT
python -m binance_bars fetch --market futures --symbol BTCUSDT \
    --start 2024-12-01 --end 2024-12-31 --output ./BTCUSDT_1m.parquet --mode append
```

**`start` / `end` are UTC calendar days**, both inclusive (`YYYY-MM-DD` str or
`datetime.date`; a `datetime` or an epoch integer is rejected). The frame
holds exactly the bars with
`start 00:00 UTC <= open_time < (end + 1 day) 00:00 UTC`. Paging through the
1000-bars-per-request limit is automatic. When fetching "up to today", build
the end date from `datetime.now(timezone.utc).date()`, not `date.today()`.

**The still-forming bar.** If the range reaches the current minute, Binance
serves the open bar with its values so far. Fetch closed days, or drop the
last bar yourself.

**Incremental append**: read the last stored `open_time`, fetch from that
day, and append (`Mode.APPEND` dedups by `open_time` and writes atomically; it
raises if the file's columns differ from the incoming frame):

```python
from binance_bars import Mode, read_last_open_time, write_parquet

last = read_last_open_time(path)     # int UTC ms; None if file doesn't exist yet
df = fetch_klines("futures", "BTCUSDT", start=..., end=...)
write_parquet(df, path, mode=Mode.APPEND)
```

## D. Output schema

Binance serves real UTC milliseconds and labels a bar by its opening minute;
the package passes values through unchanged. Full contract:
`docs/data-contract.md`.

| Column | dtype | Notes |
|---|---|---|
| `open_time` | int64 | **start** of the one-minute bar, real UTC, ms since the epoch; `Mode.APPEND` dedup key |
| `open` / `high` / `low` / `close` | float64 | OHLC |
| `volume` | float64 | base-asset volume |
| `close_time` | int64 | last millisecond of the bar (`open_time + 59_999`) |

A minute Binance has no data for is absent; nothing is filled.

## E. Sibling package cross-reference (vs shioaji-bars)

| Concept | binance-bars (this package) | shioaji-bars (sibling) |
|---|---|---|
| Authentication | — (public REST, no API key) | `login()` / `logout()` |
| OHLCV bars | `fetch_klines(market, symbol, *, start, end)` (1-min only, UTC days) | `fetch_kbars(api, contract, *, start, end)` (1-min only, UTC days) |
| Instrument listing | `list_symbols` | `list_contracts` |
| Write / cursor | `write_parquet` / `read_last_open_time` | `write_parquet` / `read_last_open_time` |
| Bar time col | `open_time` (int64 unix-ms, bar start) | `open_time` (int64 unix-ms, bar start) |

The six core bar columns (`open_time`, `open`, `high`, `low`, `close`,
`volume`) share name, type and meaning across the two packages. This package
adds `close_time`; the sibling adds `amount`.

## F. Troubleshooting

| Symptom | Likely cause / fix |
|---|---|
| `TypeError: start must be a YYYY-MM-DD str ...` | A `datetime` or an epoch integer was passed. Pass a UTC day. |
| `httpx.HTTPStatusError` 400 | Unknown symbol or wrong market. Check with `list_symbols`. |
| `RateLimitedError` | HTTP 429 twice in a row. Wait and re-run; `Mode.APPEND` makes re-runs safe. |
| `IpBannedError` | HTTP 418. Stop; do not retry until the ban lifts. |
| `ValueError: cannot append to ...` | The stored file has other columns (for example written by another tool). Write to a new path. |
