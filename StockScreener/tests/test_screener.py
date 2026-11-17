import csv
import json
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from StockScreener.application import DailyScreeningService
from StockScreener.core.models import (
    Candle,
    DeliveryRecord,
    DeliverySession,
    Instrument,
)
from StockScreener.providers.kite import parse_kite_date
from StockScreener.strategies.delivery_average_spike.strategy import (
    DeliveryAverageSpikeStrategy,
)
from StockScreener.strategies.delivery_momentum.strategy import (
    DeliveryMomentumStrategy,
    StrategyConfigurationError,
)

CONFIG_PATH = (
    Path(__file__).resolve().parents[1]
    / "strategies"
    / "delivery_momentum"
    / "config.json"
)
AVERAGE_SPIKE_CONFIG_PATH = (
    Path(__file__).resolve().parents[1]
    / "strategies"
    / "delivery_average_spike"
    / "config.json"
)


def load_config():
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


def load_average_spike_config():
    return json.loads(AVERAGE_SPIKE_CONFIG_PATH.read_text(encoding="utf-8"))


def session(trading_date, symbol="TEST", quantity=100):
    return DeliverySession(
        trading_date,
        {symbol: DeliveryRecord(symbol=symbol, quantity=quantity)},
    )


def rising_candles(count, current_session):
    first_date = current_session - timedelta(days=count - 1)
    candles = []
    for index in range(count):
        close = 100.0 + index
        candles.append(
            Candle(
                trading_date=first_date + timedelta(days=index),
                open=close - 1,
                high=close + 1,
                low=close - 2,
                close=close,
                volume=1000,
            )
        )
    return candles


def delivery_history(current_date, current_quantity, historical_quantities):
    quantities = [current_quantity, *historical_quantities]
    return [
        session(current_date - timedelta(days=index), quantity=quantity)
        for index, quantity in enumerate(quantities)
    ]


class StrategyPolicyTests(unittest.TestCase):
    def test_config_prohibits_third_party_screeners(self):
        strategy = DeliveryMomentumStrategy(load_config())
        self.assertEqual("delivery-momentum", strategy.name)
        self.assertFalse(strategy.config["dataPolicy"]["allowThirdPartyScreeners"])
        self.assertEqual("kite", strategy.config["dataPolicy"]["marketDataProvider"])

    def test_non_kite_market_provider_is_rejected(self):
        config = load_config()
        config["dataPolicy"]["marketDataProvider"] = "another-screener"
        with self.assertRaises(StrategyConfigurationError):
            DeliveryMomentumStrategy(config)

    def test_market_cap_cannot_be_enabled_without_kite_support(self):
        config = load_config()
        config["marketCapCrore"]["enabled"] = True
        with self.assertRaisesRegex(StrategyConfigurationError, "Kite does not provide"):
            DeliveryMomentumStrategy(config)

    def test_fundamentals_cannot_be_enabled_without_kite_support(self):
        config = load_config()
        config["requireFundamentals"] = True
        with self.assertRaisesRegex(StrategyConfigurationError, "Kite does not provide"):
            DeliveryMomentumStrategy(config)


class DeliveryMomentumTests(unittest.TestCase):
    def setUp(self):
        self.strategy = DeliveryMomentumStrategy(load_config())
        self.current_date = date(2026, 8, 21)
        self.previous_date = date(2026, 8, 20)

    def test_delivery_ratio_is_inclusive_at_three(self):
        signals = self.strategy.delivery_signals(
            session(self.current_date, quantity=300),
            session(self.previous_date, quantity=100),
        )
        self.assertEqual(1, len(signals))
        self.assertEqual(3.0, signals[0].ratio)

    def test_zero_previous_delivery_is_rejected(self):
        signals = self.strategy.delivery_signals(
            session(self.current_date, quantity=300),
            session(self.previous_date, quantity=0),
        )
        self.assertEqual([], signals)

    def test_etf_is_excluded_using_kite_instrument_name(self):
        etf = Instrument("GOLDADD", 1, "DSP GOLD ETF", "EQ")
        stock = Instrument("TEST", 2, "TEST INDUSTRIES", "EQ")
        self.assertFalse(self.strategy.accepts_instrument(etf))
        self.assertTrue(self.strategy.accepts_instrument(stock))

    def test_full_252_sessions_and_kite_close_rules_pass(self):
        signal = self.strategy.delivery_signals(
            session(self.current_date, quantity=300),
            session(self.previous_date, quantity=100),
        )[0]
        evaluation = self.strategy.evaluate(
            signal,
            rising_candles(252, self.current_date),
            self.current_date,
            self.previous_date,
        )
        self.assertTrue(evaluation.passed)
        self.assertGreater(evaluation.candidate.sma_fast, evaluation.candidate.sma_slow)

    def test_251_sessions_are_rejected(self):
        signal = self.strategy.delivery_signals(
            session(self.current_date, quantity=300),
            session(self.previous_date, quantity=100),
        )[0]
        evaluation = self.strategy.evaluate(
            signal,
            rising_candles(251, self.current_date),
            self.current_date,
            self.previous_date,
        )
        self.assertEqual("insufficient_history", evaluation.reason)

    def test_close_confirmation_uses_kite_candles(self):
        signal = self.strategy.delivery_signals(
            session(self.current_date, quantity=300),
            session(self.previous_date, quantity=100),
        )[0]
        candles = rising_candles(252, self.current_date)
        previous = candles[-2]
        candles[-1] = Candle(
            trading_date=self.current_date,
            open=previous.close,
            high=previous.close,
            low=previous.low,
            close=previous.close,
            volume=1000,
        )
        evaluation = self.strategy.evaluate(
            signal, candles, self.current_date, self.previous_date
        )
        self.assertEqual("close_confirmation", evaluation.reason)


class DeliveryAverageSpikeTests(unittest.TestCase):
    def setUp(self):
        self.strategy = DeliveryAverageSpikeStrategy(load_average_spike_config())
        self.current_date = date(2026, 8, 21)

    def test_twenty_times_126_day_average_is_inclusive(self):
        sessions = delivery_history(self.current_date, 2000, [100] * 252)
        signals = self.strategy.delivery_signals(sessions)
        self.assertEqual(1, len(signals))
        self.assertEqual(20.0, signals[0].ratio_to_average_126d)
        self.assertEqual(20.0, signals[0].ratio_to_average_252d)
        self.assertEqual("126d,252d", signals[0].qualifying_lookbacks)

    def test_current_delivery_is_excluded_from_trailing_average(self):
        sessions = delivery_history(self.current_date, 2000, [100] * 252)
        signal = self.strategy.delivery_signals(sessions)[0]
        self.assertEqual(100.0, signal.average_delivery_126d)
        self.assertEqual(100.0, signal.average_delivery_252d)

    def test_below_twenty_times_both_averages_is_rejected(self):
        sessions = delivery_history(self.current_date, 1999, [100] * 252)
        self.assertEqual([], self.strategy.delivery_signals(sessions))

    def test_stock_with_only_complete_six_month_history_can_pass(self):
        sessions = delivery_history(self.current_date, 2000, [100] * 252)
        for index in range(127, 253):
            sessions[index] = DeliverySession(sessions[index].trading_date, {})
        signal = self.strategy.delivery_signals(sessions)[0]
        self.assertEqual(20.0, signal.ratio_to_average_126d)
        self.assertIsNone(signal.ratio_to_average_252d)
        self.assertEqual("126d", signal.qualifying_lookbacks)

    def test_one_year_average_can_qualify_when_six_month_does_not(self):
        # 126 recent days at 100 and 126 older days at 1 gives a 252-day
        # average of 50.5. Current delivery 1010 is 20x that yearly average.
        sessions = delivery_history(
            self.current_date, 1010, [100] * 126 + [1] * 126
        )
        signal = self.strategy.delivery_signals(sessions)[0]
        self.assertEqual(10.1, signal.ratio_to_average_126d)
        self.assertEqual(20.0, signal.ratio_to_average_252d)
        self.assertEqual("252d", signal.qualifying_lookbacks)

    def test_etf_is_excluded_using_kite_metadata(self):
        etf = Instrument("GOLDADD", 1, "DSP GOLD ETF", "EQ")
        stock = Instrument("TEST", 2, "TEST INDUSTRIES", "EQ")
        self.assertFalse(self.strategy.accepts_instrument(etf))
        self.assertTrue(self.strategy.accepts_instrument(stock))


class ProviderAndCalendarTests(unittest.TestCase):
    def test_actual_kite_compact_timezone_timestamp(self):
        self.assertEqual(
            date(2026, 8, 21), parse_kite_date("2026-08-21T00:00:00+0530")
        )

    def test_indian_market_timezone_is_explicit(self):
        timezone = ZoneInfo("Asia/Kolkata")
        timestamp = datetime(2026, 8, 22, 12, 0, tzinfo=timezone)
        self.assertEqual(timedelta(hours=5, minutes=30), timestamp.utcoffset())


class FakeDeliveryProvider:
    def latest_sessions(self, as_of, count):
        sessions = [session(date(2026, 8, 21), quantity=300), session(
            date(2026, 8, 20), quantity=100
        )]
        return sessions[:count]


class FakeMarketProvider:
    def verify(self):
        pass

    def instruments(self, cache_date):
        return {"TEST": Instrument("TEST", 123, "TEST INDUSTRIES", "EQ")}

    def history(self, symbol, instrument_token, as_of):
        return rising_candles(252, as_of)


class FakeAverageDeliveryProvider:
    def latest_sessions(self, as_of, count):
        if count != 253:
            raise AssertionError(f"Expected 253 sessions, received {count}")
        return delivery_history(date(2026, 8, 21), 2000, [100] * 252)


class FakeMetadataOnlyMarketProvider:
    def __init__(self):
        self.history_called = False

    def verify(self):
        pass

    def instruments(self, cache_date):
        return {"TEST": Instrument("TEST", 123, "TEST INDUSTRIES", "EQ")}

    def history(self, symbol, instrument_token, as_of):
        self.history_called = True
        raise AssertionError("Delivery-average strategy must not request price history")


class FakeOutput:
    def __init__(self):
        self.result = None

    def write(self, result):
        self.result = result
        return Path("result.csv"), Path("report.md")


class ApplicationArchitectureTests(unittest.TestCase):
    def test_service_depends_on_replaceable_providers(self):
        output = FakeOutput()
        service = DailyScreeningService(
            delivery_provider=FakeDeliveryProvider(),
            market_data_provider=FakeMarketProvider(),
            strategy=DeliveryMomentumStrategy(load_config()),
            output=output,
            timezone=ZoneInfo("Asia/Kolkata"),
            timezone_name="Asia/Kolkata",
        )
        result, _ = service.run(date(2026, 8, 22))
        self.assertEqual(1, len(result.candidates))
        self.assertIs(result, output.result)

    def test_average_spike_requests_one_year_and_no_price_history(self):
        output = FakeOutput()
        market_data = FakeMetadataOnlyMarketProvider()
        service = DailyScreeningService(
            delivery_provider=FakeAverageDeliveryProvider(),
            market_data_provider=market_data,
            strategy=DeliveryAverageSpikeStrategy(load_average_spike_config()),
            output=output,
            timezone=ZoneInfo("Asia/Kolkata"),
            timezone_name="Asia/Kolkata",
        )
        result, _ = service.run(date(2026, 8, 22))
        self.assertEqual(1, len(result.candidates))
        self.assertEqual(20.0, result.candidates[0].delivery_ratio)
        self.assertFalse(market_data.history_called)


class RealOutputContractTests(unittest.TestCase):
    def test_kite_only_2026_08_21_output_invariants(self):
        path = (
            Path(__file__).resolve().parents[1]
            / "screening-output"
            / "2026-08-21-delivery-momentum-kite.csv"
        )
        with path.open("r", encoding="utf-8", newline="") as source:
            rows = list(csv.DictReader(source))

        self.assertEqual(30, len(rows))
        self.assertNotIn("market_cap_crore", rows[0])
        self.assertTrue(
            {"MOGSEC", "LIQGRWBEES", "GOLDADD", "EBBETF0430", "GROWWLIQID"}
            .isdisjoint({row["symbol"] for row in rows})
        )
        for row in rows:
            self.assertGreaterEqual(float(row["delivery_ratio"]), 3.0)
            self.assertGreaterEqual(int(row["history_sessions"]), 252)
            self.assertGreaterEqual(float(row["percent_of_lookback_high"]), 75)
            self.assertGreater(float(row["close"]), float(row["sma_fast"]))
            self.assertGreater(float(row["sma_fast"]), float(row["sma_slow"]))


if __name__ == "__main__":
    unittest.main()
