# Run LEAN locally with Zerodha

This repository keeps the LEAN engine and the Zerodha brokerage plugin
separate. `run-live-zerodha.sh` joins them at runtime without placing
credentials in tracked configuration.

## One-time build

From the repository root:

```zsh
dotnet build Lean/QuantConnect.Lean.sln
dotnet build Lean.Brokerages.Zerodha/QuantConnect.ZerodhaBrokerage/QuantConnect.ZerodhaBrokerage.csproj
```

## Each trading day

1. Run `python3 KiteCallbackTest/app.py` from the repository root and complete
   the Kite login at
   `http://localhost:3000/kite/login`.
2. Confirm the callback reports success. It writes `KITE_ACCESS_TOKEN` to
   the ignored `KiteCallbackTest/.env` file.
3. Start LEAN with:

```zsh
zsh Lean/run-live-zerodha.sh
```

The script creates `Lean/Launcher/config.zerodha.local.json`, which is ignored
by Git. It selects the existing `live-zerodha` environment, injects the daily
API key/access token, and tells LEAN to load the compiled Zerodha plugin.
It explicitly runs `ZerodhaConnectionSmokeTestAlgorithm`, which subscribes to
RELIANCE and contains no order-submission calls. Stop it with `Ctrl+C` after
the first received-data log line.

Do not replace the smoke-test algorithm with a trading strategy until the
quote-only test has succeeded and you have paper-tested the strategy.
