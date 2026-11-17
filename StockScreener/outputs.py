import csv
from dataclasses import fields
from datetime import date

from StockScreener.core.interfaces import ScreeningOutput


class CsvMarkdownOutput(ScreeningOutput):
    MOMENTUM_FIELDS = [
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
    AVERAGE_SPIKE_FIELDS = [
        "symbol",
        "current_session",
        "delivery_quantity",
        "delivery_ratio",
        "average_delivery_126d",
        "ratio_to_average_126d",
        "average_delivery_252d",
        "ratio_to_average_252d",
        "qualifying_lookbacks",
    ]

    def __init__(self, output_dir):
        self.output_dir = output_dir

    def write(self, result):
        self.output_dir.mkdir(parents=True, exist_ok=True)
        stem = f"{result.current_session.isoformat()}-{result.strategy_name}-kite"
        csv_path = self.output_dir / (stem + ".csv")
        report_path = self.output_dir / (stem + "-report.md")
        field_names = self._field_names(result)
        with csv_path.open("w", encoding="utf-8", newline="") as destination:
            writer = csv.DictWriter(destination, fieldnames=field_names)
            writer.writeheader()
            for candidate in result.candidates:
                writer.writerow(self._row(candidate))
        report_path.write_text(self._report(result, csv_path), encoding="utf-8")
        return csv_path, report_path

    def _field_names(self, result):
        if result.candidates:
            return [item.name for item in fields(result.candidates[0])]
        if result.strategy_name == "delivery-average-spike":
            return self.AVERAGE_SPIKE_FIELDS
        return self.MOMENTUM_FIELDS

    @staticmethod
    def _row(candidate):
        row = {}
        for item in fields(candidate):
            value = getattr(candidate, item.name)
            if isinstance(value, date):
                value = value.isoformat()
            elif isinstance(value, float):
                value = f"{value:.2f}"
            elif value is None:
                value = ""
            row[item.name] = value
        return row

    @staticmethod
    def _report(result, csv_path):
        if result.strategy_name == "delivery-average-spike":
            delivery_label = "Raw >=20x trailing-average delivery passes"
            final_label = "Final delivery-average spike candidates"
            method = (
                "- Delivery baseline: previous 126 and 252 completed NSE "
                "trading sessions; current session excluded.\n"
                "- Qualification: current delivery is at least 20x either "
                "complete trailing average."
            )
        else:
            delivery_label = "Raw 3x previous-session delivery passes"
            final_label = "Final Kite technical candidates"
            method = "- Price, OHLC, and technical calculations: Kite Connect."
        exclusions = ", ".join(
            f"{key}={value}"
            for key, value in sorted(result.exclusions.items())
        ) or "none"
        return """# {strategy}: {current}

Generated at `{generated}` using `{timezone}`.

This is a research watchlist, not a recommendation to trade.

## Data policy

- Instrument mapping and EQ/ETF metadata: Kite Connect.
{method}
- ETF exclusion: Kite instrument names containing `ETF`.
- Delivery quantity only: official NSE end-of-day delivery file.
- Third-party stock screeners: prohibited.
- Market-cap filter: not applied because Kite does not provide market cap.
- Fundamental filter: not applied because Kite does not provide fundamentals.

## Sessions and results

- Current completed NSE session: {current}
- Previous completed NSE session: {previous}
- {delivery_label}: {delivery}
- Mapped Kite symbols: {mapped}
- {final_label}: {final}
- Exclusions: {exclusions}

Output: `{output}`
""".format(
            strategy=result.strategy_name,
            current=result.current_session.isoformat(),
            previous=result.previous_session.isoformat(),
            generated=result.generated_at.isoformat(timespec="seconds"),
            timezone=result.timezone_name,
            method=method,
            delivery_label=delivery_label,
            final_label=final_label,
            delivery=result.raw_delivery_passes,
            mapped=result.mapped_symbols,
            final=len(result.candidates),
            exclusions=exclusions,
            output=csv_path.name,
        )
