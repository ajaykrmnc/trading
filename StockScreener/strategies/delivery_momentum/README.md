# Delivery momentum strategy

This end-of-day strategy compares the latest two completed NSE trading
sessions. On weekends and exchange holidays it does not treat calendar days as
market sessions.

## Active rules

1. Official NSE delivery quantity is at least 3x the previous session.
2. Kite instrument type is EQ and its Kite instrument name does not contain
   `ETF`.
3. Kite daily close is above the previous Kite close or previous Kite high.
4. All 252 Kite daily sessions needed for the lookback are available.
5. Kite close is at least 75% of the highest high in those 252 sessions.
6. Kite close is above SMA(150) and SMA(200), and SMA(150) is above SMA(200).

## Explicitly inactive rules

- Market cap from INR 1,000 through INR 100,000 crore: inactive because Kite
  does not provide market cap.
- Sales growth, profit growth, and OPM comparisons: inactive because Kite does
  not provide company fundamentals.

The configuration rejects third-party stock screeners and fails if either
unsupported rule is enabled. This produces a technical candidate list, not the
fully fundamental-qualified list originally envisioned and not a trade
recommendation.
