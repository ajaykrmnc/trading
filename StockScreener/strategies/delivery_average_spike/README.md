# Delivery average spike strategy

This end-of-day strategy finds NSE stocks whose latest completed delivery
quantity is at least 20 times normal trailing delivery.

## Rules

1. Delivery quantities come only from official NSE end-of-day files.
2. The current session is excluded from the historical average.
3. Six months means the previous 126 trading sessions; one year means the
   previous 252 trading sessions.
4. A stock passes when the latest delivery quantity is at least 20x either
   complete trailing average (`lookbackMatchMode: any`).
5. Kite instrument type must be EQ and its Kite name must not contain `ETF`.

The output includes both averages and both ratios, making the qualifying
lookback auditable. A missing trading-session record makes that lookback
unavailable rather than silently treating its delivery as zero.
