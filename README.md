# binance-bars

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

Public-API one-minute OHLCV bar fetcher for Binance Spot + USD-M Futures. CLI + Python lib dual API. Parquet output. No API key required.

> **Usage skill:** an agent-oriented usage guide lives at
> [`skills/binance-bars/SKILL.md`](skills/binance-bars/SKILL.md).

## Install

```bash
pip install git+https://github.com/Yeimaoz/binance-bars.git@v0.3.0
```

## Quickstart

### CLI

```bash
# List symbols
python -m binance_bars list-symbols --market futures --quote USDT

# Fetch 1-min klines (start/end are UTC days, YYYY-MM-DD, both inclusive)
python -m binance_bars fetch \
    --market futures --symbol BTCUSDT \
    --start 2024-12-01 --end 2024-12-31 \
    --output ./BTCUSDT_1m.parquet --mode append
```

### Python lib

```python
from binance_bars import fetch_klines, list_symbols

df = fetch_klines(market="futures", symbol="BTCUSDT",
                  start="2024-12-01", end="2024-12-31")
usdt_pairs = list_symbols(market="spot", quote="USDT")
```

## Capability matrix

| Subcommand | Lib method | Endpoint | Auth |
|---|---|---|---|
| `list-symbols` | `list_symbols` | `/exchangeInfo` | none |
| `fetch` | `fetch_klines` | `/klines` (spot or futures) | none |

The package serves one-minute bars only and builds no other timeframe: build
them downstream.

## DataFrame schema

Full contract: [`docs/data-contract.md`](docs/data-contract.md).

### fetch_klines

| Column | dtype | Notes |
|---|---|---|
| `open_time` | int64 | **start** of the one-minute bar, ms since the epoch, real UTC |
| `open` / `high` / `low` / `close` | float64 | OHLC |
| `volume` | float64 | base-asset volume |
| `close_time` | int64 | last millisecond of the bar (`open_time + 59_999`) |

`start` and `end` are UTC calendar days (`YYYY-MM-DD` str or `datetime.date`),
both inclusive and both required. The frame holds exactly the bars with
`start 00:00 UTC <= open_time < (end + 1 day) 00:00 UTC`. Binance returns at
most 1000 bars per request; the range is paged through automatically.

If the range includes the current minute, Binance also serves the bar that is
still forming. Fetch closed days, or drop that bar yourself.

### write_parquet / read_last_open_time

`Mode.APPEND` merges with the existing file, keeps the last row per
`open_time` and sorts by it. It raises `ValueError` if the frame has no
`open_time` or the existing file's columns differ from the incoming frame.
`Mode.OVERWRITE` replaces the file, `Mode.SKIP` leaves an existing file alone.
Writes are atomic (`.tmp`, then rename). `read_last_open_time(path)` returns
the largest stored `open_time`, or `None`.

## Symbol format

Binance uses concatenated base+quote, uppercase, no separator: `BTCUSDT`, `ETHUSDT`, `SOLUSDT`. An unknown symbol is rejected by Binance with HTTP 400, which raises.

## Schema diff vs `shioaji-bars`

The six core bar columns are aligned with the sibling lib `shioaji-bars`: `open_time` (int64 ms, real UTC, bar start), `open`, `high`, `low`, `close`, `volume`. `volume` keeps each market's own unit. Everything else is market-specific: this lib adds `close_time`, the sibling adds `amount`.

## Rate limit handling

- Binance public API uses IP-based weight limits.
- Library reads `Retry-After` on HTTP 429 → sleeps + retries once; a second 429 raises `RateLimitedError`.
- HTTP 418 (IP banned) → raises `IpBannedError` immediately (no retry).
- Any other HTTP error raises.

## Testing

```bash
pip install -e .[dev]
pytest -v                   # unit tests (e2e skipped by default)
RUN_E2E=1 pytest -m e2e -v  # real-API tests (requires network)
```

## Related

- [`binance-aggtrades`](https://github.com/Yeimaoz/binance-aggtrades): aggTrades daily archives.
- [`binance-depth`](https://github.com/Yeimaoz/binance-depth): order-book recording.
- [`shioaji-bars`](https://github.com/Yeimaoz/shioaji-bars): Taiwan-market one-minute bars.

## License

MIT
