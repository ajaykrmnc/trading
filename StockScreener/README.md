# Extensible Kite stock screener

The screener runs strategy modules against completed Indian trading sessions.
It is structured so additional strategies can be added without changing the
Kite or NSE adapters.

## Data policy

- Kite Connect is the only source for instruments, daily OHLC, price history,
  and technical calculations.
- ETFs are excluded using Kite's own instrument name metadata.
- Official NSE end-of-day files supply only delivery quantity because Kite
  does not expose delivery quantity.
- Third-party stock screeners are prohibited.
- Market-cap and fundamental filters are disabled because Kite does not expose
  market cap, sales, profit, or OPM. They must not be silently approximated.

The policy is enforced in
`strategies/delivery_momentum/config.json`. Enabling an unsupported filter makes
the program fail with a clear configuration error.

## Session behavior

All dates use `Asia/Kolkata`. “Today and yesterday” means the latest two
completed NSE trading sessions. On Saturday 22 August 2026, those sessions are
Friday 21 August and Thursday 20 August. The delivery strategy is end-of-day;
today's delivery quantity cannot be known intraday.

## Daily run

After NSE publishes the delivery file, create the daily Kite token:

```zsh
python3 KiteCallbackTest/app.py
```

Complete login, stop the callback with `Ctrl+C`, then run:

```zsh
python3 StockScreener/screener.py
```

To reproduce a completed session:

```zsh
python3 StockScreener/screener.py --as-of 2026-08-21
```

Results are written to `StockScreener/screening-output/`. Provider responses
are cached in the Git-ignored `StockScreener/cache/` directory so interrupted
runs can resume.

## Adding another strategy

1. Add a folder under `StockScreener/strategies/`.
2. Implement the `ScreeningStrategy` interface from `core/interfaces.py`.
3. Add its configuration and explicit data policy.
4. Register it in `build_service` and the `--strategy` choices.
5. Add deterministic rule tests.

The application service depends on interfaces, not Kite/NSE implementations;
providers and output formats can therefore be replaced independently.
