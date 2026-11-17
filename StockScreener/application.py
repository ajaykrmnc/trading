from collections import Counter
from datetime import datetime

from StockScreener.core.result import ScreeningResult


class DailyScreeningService:
    """Orchestrates providers and a strategy through their abstractions."""

    def __init__(
        self,
        delivery_provider,
        market_data_provider,
        strategy,
        output,
        timezone,
        timezone_name,
    ):
        self.delivery_provider = delivery_provider
        self.market_data_provider = market_data_provider
        self.strategy = strategy
        self.output = output
        self.timezone = timezone
        self.timezone_name = timezone_name

    def run(self, as_of):
        self.market_data_provider.verify()
        sessions = self.delivery_provider.latest_sessions(
            as_of, self.strategy.delivery_session_count
        )
        current, previous = sessions[:2]
        signals = self.strategy.delivery_signals(sessions)
        instruments = self.market_data_provider.instruments(current.trading_date)

        exclusions = Counter()
        candidates = []
        mapped = 0
        for index, signal in enumerate(signals, 1):
            instrument = instruments.get(signal.symbol)
            if instrument is None:
                exclusions["unmapped_instrument"] += 1
                continue
            mapped += 1
            if not self.strategy.accepts_instrument(instrument):
                exclusions["non_stock_instrument"] += 1
                continue
            try:
                candles = []
                if self.strategy.requires_market_history:
                    candles = self.market_data_provider.history(
                        signal.symbol, instrument.token, current.trading_date
                    )
                evaluation = self.strategy.evaluate(
                    signal,
                    candles,
                    current.trading_date,
                    previous.trading_date,
                )
            except RuntimeError:
                exclusions["market_data_error"] += 1
                continue
            if evaluation.passed:
                candidates.append(evaluation.candidate)
            else:
                exclusions[evaluation.reason] += 1
            if index % 25 == 0 or index == len(signals):
                print(f"Processed signals: {index}/{len(signals)}")

        candidates.sort(key=lambda item: (-item.delivery_ratio, item.symbol))
        result = ScreeningResult(
            strategy_name=self.strategy.name,
            current_session=current.trading_date,
            previous_session=previous.trading_date,
            raw_delivery_passes=len(signals),
            mapped_symbols=mapped,
            candidates=candidates,
            exclusions=dict(exclusions),
            generated_at=datetime.now(self.timezone),
            timezone_name=self.timezone_name,
        )
        paths = self.output.write(result)
        return result, paths
