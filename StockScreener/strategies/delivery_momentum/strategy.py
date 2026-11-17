import json

from StockScreener.core.interfaces import ScreeningStrategy
from StockScreener.core.models import DeliverySignal, Evaluation, ScreenCandidate


class StrategyConfigurationError(RuntimeError):
    pass


class DeliveryMomentumStrategy(ScreeningStrategy):
    def __init__(self, config):
        self.config = config
        self._validate()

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
                "Only Kite may provide market and technical data"
            )
        if policy.get("deliveryDataProvider") != "nse-official":
            raise StrategyConfigurationError(
                "Delivery quantity must come from the official NSE file"
            )
        if policy.get("allowThirdPartyScreeners") is not False:
            raise StrategyConfigurationError("Third-party stock screeners are prohibited")
        if self.config.get("marketCapCrore", {}).get("enabled"):
            raise StrategyConfigurationError(
                "Market-cap filtering cannot be enabled: Kite does not provide it"
            )
        if self.config.get("requireFundamentals"):
            raise StrategyConfigurationError(
                "Fundamental filtering cannot be enabled: Kite does not provide it"
            )
        if len(self.config.get("smaPeriods", [])) != 2:
            raise StrategyConfigurationError("smaPeriods must contain two periods")

    def delivery_signals(self, sessions, previous_session=None):
        # Accept the former two-argument form for callers using the strategy
        # directly, while the application passes a newest-first session list.
        if previous_session is None:
            current_session, previous_session = sessions[:2]
        else:
            current_session = sessions
        minimum = float(self.config["deliveryRatioMinimum"])
        signals = []
        for symbol, current in current_session.records.items():
            previous = previous_session.records.get(symbol)
            if previous is None or previous.quantity <= 0:
                continue
            ratio = current.quantity / previous.quantity
            if ratio >= minimum:
                signals.append(
                    DeliverySignal(
                        symbol=symbol,
                        current_quantity=current.quantity,
                        previous_quantity=previous.quantity,
                        ratio=ratio,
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
        lookback = int(self.config["highLookbackTradingDays"])
        fast_period, slow_period = sorted(
            int(value) for value in self.config["smaPeriods"]
        )
        required = max(lookback, slow_period)
        if self.config.get("requireFullHighLookback", True) and len(candles) < required:
            return Evaluation(None, "insufficient_history")
        if len(candles) < slow_period:
            return Evaluation(None, "insufficient_history")
        if candles[-1].trading_date != current_session:
            return Evaluation(None, "stale_current_session")
        if candles[-2].trading_date != previous_session:
            return Evaluation(None, "missing_previous_session")

        current = candles[-1]
        previous = candles[-2]
        mode = self.config["dailyCloseConfirmation"]
        if mode == "close_above_previous_close_or_high":
            close_passes = (
                current.close > previous.close or current.close > previous.high
            )
        elif mode == "close_above_previous_high":
            close_passes = current.close > previous.high
        else:
            raise StrategyConfigurationError(
                f"Unsupported dailyCloseConfirmation: {mode}"
            )
        if not close_passes:
            return Evaluation(None, "close_confirmation")

        lookback_high = max(candle.high for candle in candles[-lookback:])
        sma_fast = sum(candle.close for candle in candles[-fast_period:]) / fast_period
        sma_slow = sum(candle.close for candle in candles[-slow_period:]) / slow_period
        minimum_fraction = float(self.config["minimumFractionOf52WeekHigh"])
        technical_passes = (
            current.close >= minimum_fraction * lookback_high
            and current.close > sma_fast
            and current.close > sma_slow
            and sma_fast > sma_slow
        )
        if not technical_passes:
            return Evaluation(None, "technical_filter")

        return Evaluation(
            ScreenCandidate(
                symbol=signal.symbol,
                current_session=current_session,
                previous_session=previous_session,
                delivery_ratio=signal.ratio,
                delivery_quantity=signal.current_quantity,
                previous_delivery_quantity=signal.previous_quantity,
                close=current.close,
                previous_close=previous.close,
                previous_high=previous.high,
                previous_low=previous.low,
                lookback_high=lookback_high,
                sma_fast=sma_fast,
                sma_slow=sma_slow,
                percent_of_lookback_high=100 * current.close / lookback_high,
                history_sessions=len(candles),
            ),
            None,
        )
