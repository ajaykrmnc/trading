import io
import unittest
from contextlib import redirect_stdout
from datetime import date

from StockScreener.core.models import DeliverySession
from StockScreener.providers.nse_delivery import NseDeliveryDataProvider


class InMemoryDeliveryProvider(NseDeliveryDataProvider):
    def __init__(self):
        self.lookback_days = 15

    def _download(self, trading_date):
        return trading_date

    @staticmethod
    def _read(trading_date, path):
        return DeliverySession(trading_date, {})


class NseDeliveryProgressTests(unittest.TestCase):
    def test_reports_start_periodic_progress_and_completion(self):
        provider = InMemoryDeliveryProvider()
        output = io.StringIO()

        with redirect_stdout(output):
            sessions = provider.latest_sessions(date(2026, 8, 24), 12)

        self.assertEqual(12, len(sessions))
        lines = output.getvalue().splitlines()
        self.assertEqual(
            [
                "Loading NSE delivery sessions: 0/12 (0%)",
                "Loading NSE delivery sessions: 10/12 (83%); reached 2026-08-11",
                "Loading NSE delivery sessions: 12/12 (100%); reached 2026-08-07",
            ],
            lines,
        )


if __name__ == "__main__":
    unittest.main()
