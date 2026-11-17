import json

from StockScreener.core.interfaces import ScreeningStrategy
from StockScreener.core.models import (
    DeliveryAverageSignal,
    DeliveryAverageSpikeCandidate,
    Evaluation,
)
from StockScreener.strategies.delivery_momentum.strategy import (
    StrategyConfigurationError,
)


class DeliveryAverageSpikeStrategy(ScreeningStrategy):
    """Find an exceptional delivery day relative to trailing normal delivery."""

    requires_market_history = False

    def __init__(self, config):
        self.config = config
        self._validate()
        self.lookbacks = tuple(
            sorted(int(value) for value in config["averageLookbackTradingDays"])
        )
        # The current session is excluded from every trailing average.
        self.delivery_session_count = max(self.lookbacks) + 1

    @classmethod
    def from_file(cls, path):
        return cls(json.loads(path.read_text(encoding="utf-8")))

    @property
    def name(self):
        return self.config["name"]

    def _validate(self):
        policy = self.config.get("dataPolicy", {})
        if policy.get("marketDataProvider") != "kite":
            raise StrategyConfigurationError(
                "Only Kite may provide instrument metadata"
            )
        if policy.get("deliveryDataProvider") != "nse-official":
            raise StrategyConfigurationError(
                "Delivery quantity must come from the official NSE file"
            )
        if policy.get("allowThirdPartyScreeners") is not False:
            raise StrategyConfigurationError(
                "Third-party stock screeners are prohibited"
            )

        lookbacks = self.config.get("averageLookbackTradingDays", [])
        if sorted(lookbacks) != [126, 252]:
            raise StrategyConfigurationError(
                "averageLookbackTradingDays must contain 126 and 252"
            )
        if float(self.config.get("deliveryRatioMinimum", 0)) <= 0:
            raise StrategyConfigurationError("deliveryRatioMinimum must be positive")
        if self.config.get("lookbackMatchMode") != "any":
            raise StrategyConfigurationError("lookbackMatchMode must be 'any'")

    def delivery_signals(self, sessions):
        if len(sessions) < self.delivery_session_count:
            raise RuntimeError(
                f"Strategy requires {self.delivery_session_count} delivery sessions"
            )

        current = sessions[0]
        minimum = float(self.config["deliveryRatioMinimum"])
        signals = []
        for symbol, current_record in current.records.items():
            averages = {}
            ratios = {}
            qualifying = []
            for lookback in self.lookbacks:
                quantities = [
                    item.records[symbol].quantity
                    for item in sessions[1 : lookback + 1]
                    if symbol in item.records
                ]
                if len(quantities) != lookback:
                    averages[lookback] = None
                    ratios[lookback] = None
                    continue
                average = sum(quantities) / lookback
                ratio = (
                    current_record.quantity / average if average > 0 else None
                )
                averages[lookback] = average
                ratios[lookback] = ratio
                if ratio is not None and ratio >= minimum:
                    qualifying.append(lookback)

            if not qualifying:
                continue
            available_ratios = [
                value for value in ratios.values() if value is not None
            ]
            signals.append(
                DeliveryAverageSignal(
                    symbol=symbol,
                    current_quantity=current_record.quantity,
                    average_delivery_126d=averages[126],
                    ratio_to_average_126d=ratios[126],
                    average_delivery_252d=averages[252],
                    ratio_to_average_252d=ratios[252],
                    delivery_ratio=max(available_ratios),
                    qualifying_lookbacks=",".join(
                        f"{lookback}d" for lookback in qualifying
                    ),
                )
            )
        return signals

    def accepts_instrument(self, instrument):
        universe = self.config.get("universe", {})
        if instrument.instrument_type != universe.get("instrumentType", "EQ"):
            return False
        name = instrument.name.upper()
        return not any(
            marker.upper() in name
            for marker in universe.get("excludeNameContains", [])
        )

    def evaluate(self, signal, candles, current_session, previous_session):
        return Evaluation(
            DeliveryAverageSpikeCandidate(
                symbol=signal.symbol,
                current_session=current_session,
                delivery_quantity=signal.current_quantity,
                delivery_ratio=signal.delivery_ratio,
                average_delivery_126d=signal.average_delivery_126d,
                ratio_to_average_126d=signal.ratio_to_average_126d,
                average_delivery_252d=signal.average_delivery_252d,
                ratio_to_average_252d=signal.ratio_to_average_252d,
                qualifying_lookbacks=signal.qualifying_lookbacks,
            ),
            None,
        )
