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


def load_config():
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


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
    def latest_two_sessions(self, as_of):
        return session(date(2026, 8, 21), quantity=300), session(
            date(2026, 8, 20), quantity=100
        )


class FakeMarketProvider:
    def verify(self):
        pass

    def instruments(self, cache_date):
        return {"TEST": Instrument("TEST", 123, "TEST INDUSTRIES", "EQ")}

    def history(self, symbol, instrument_token, as_of):
        return rising_candles(252, as_of)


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
