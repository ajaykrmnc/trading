import csv

from StockScreener.core.interfaces import ScreeningOutput


class CsvMarkdownOutput(ScreeningOutput):
    FIELDS = [
        "symbol",
        "current_session",
        "previous_session",
        "delivery_ratio",
        "delivery_quantity",
        "previous_delivery_quantity",
        "close",
        "previous_close",
        "previous_high",
        "previous_low",
        "lookback_high",
        "sma_fast",
        "sma_slow",
        "percent_of_lookback_high",
        "history_sessions",
    ]

    def __init__(self, output_dir):
        self.output_dir = output_dir

    def write(self, result):
        self.output_dir.mkdir(parents=True, exist_ok=True)
        stem = f"{result.current_session.isoformat()}-{result.strategy_name}-kite"
        csv_path = self.output_dir / (stem + ".csv")
        report_path = self.output_dir / (stem + "-report.md")
        with csv_path.open("w", encoding="utf-8", newline="") as destination:
            writer = csv.DictWriter(destination, fieldnames=self.FIELDS)
            writer.writeheader()
            for candidate in result.candidates:
                writer.writerow(self._row(candidate))
        report_path.write_text(self._report(result, csv_path), encoding="utf-8")
        return csv_path, report_path

    @staticmethod
    def _row(candidate):
        return {
            "symbol": candidate.symbol,
            "current_session": candidate.current_session.isoformat(),
            "previous_session": candidate.previous_session.isoformat(),
            "delivery_ratio": f"{candidate.delivery_ratio:.2f}",
            "delivery_quantity": candidate.delivery_quantity,
            "previous_delivery_quantity": candidate.previous_delivery_quantity,
            "close": f"{candidate.close:.2f}",
            "previous_close": f"{candidate.previous_close:.2f}",
            "previous_high": f"{candidate.previous_high:.2f}",
            "previous_low": f"{candidate.previous_low:.2f}",
            "lookback_high": f"{candidate.lookback_high:.2f}",
            "sma_fast": f"{candidate.sma_fast:.2f}",
            "sma_slow": f"{candidate.sma_slow:.2f}",
            "percent_of_lookback_high": f"{candidate.percent_of_lookback_high:.2f}",
            "history_sessions": candidate.history_sessions,
        }

    @staticmethod
    def _report(result, csv_path):
        exclusions = ", ".join(
            f"{key}={value}"
            for key, value in sorted(result.exclusions.items())
        ) or "none"
        return """# {strategy}: {current}

Generated at `{generated}` using `{timezone}`.

This is a research watchlist, not a recommendation to trade.

## Data policy

- Price, OHLC, instrument mapping, and technical calculations: Kite Connect.
- ETF exclusion: Kite instrument names containing `ETF`.
- Delivery quantity only: official NSE end-of-day delivery file.
- Third-party stock screeners: prohibited.
- Market-cap filter: not applied because Kite does not provide market cap.
- Fundamental filter: not applied because Kite does not provide fundamentals.

## Sessions and results

- Current completed NSE session: {current}
- Previous completed NSE session: {previous}
- Raw 3x delivery passes: {delivery}
- Mapped Kite symbols: {mapped}
- Final Kite technical candidates: {final}
- Exclusions: {exclusions}

Output: `{output}`
""".format(
            strategy=result.strategy_name,
            current=result.current_session.isoformat(),
            previous=result.previous_session.isoformat(),
            generated=result.generated_at.isoformat(timespec="seconds"),
            timezone=result.timezone_name,
            delivery=result.raw_delivery_passes,
            mapped=result.mapped_symbols,
            final=len(result.candidates),
            exclusions=exclusions,
            output=csv_path.name,
        )
