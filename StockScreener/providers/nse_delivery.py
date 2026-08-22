import csv
from datetime import timedelta
from urllib.request import Request

from StockScreener.core.interfaces import DeliveryDataProvider
from StockScreener.core.models import DeliveryRecord, DeliverySession

NSE_ARCHIVE_URL = (
    "https://archives.nseindia.com/products/content/sec_bhavdata_full_{date}.csv"
)


class NseDeliveryDataProvider(DeliveryDataProvider):
    """Official NSE delivery quantity; no screening or price decisions."""

    def __init__(self, http_client, cache_dir, user_agent, lookback_days=15):
        self.http_client = http_client
        self.cache_dir = cache_dir
        self.user_agent = user_agent
        self.lookback_days = lookback_days

    def latest_two_sessions(self, as_of):
        found = []
        candidate = as_of
        for _ in range(self.lookback_days + 1):
            if candidate.weekday() < 5:
                path = self._download(candidate)
                if path is not None:
                    found.append(self._read(candidate, path))
                    if len(found) == 2:
                        return found[0], found[1]
            candidate -= timedelta(days=1)
        raise RuntimeError("Latest two NSE delivery sessions were not found")

    def _download(self, trading_date):
        target_dir = self.cache_dir / "nse-delivery"
        target_dir.mkdir(parents=True, exist_ok=True)
        date_token = trading_date.strftime("%d%m%Y")
        target = target_dir / f"sec_bhavdata_full_{date_token}.csv"
        if target.is_file() and target.stat().st_size > 100:
            return target
        request = Request(
            NSE_ARCHIVE_URL.format(date=date_token),
            headers={"User-Agent": self.user_agent},
        )
        content = self.http_client.request_bytes(
            request, attempts=2, allow_not_found=True
        )
        if content is None:
            return None
        target.write_bytes(content)
        return target

    @staticmethod
    def _read(trading_date, path):
        records = {}
        with path.open("r", encoding="utf-8-sig", newline="") as source:
            for raw in csv.DictReader(source, skipinitialspace=True):
                row = {
                    str(key).strip(): str(value or "").strip()
                    for key, value in raw.items()
                }
                if row.get("SERIES") != "EQ":
                    continue
                symbol = row.get("SYMBOL", "")
                delivery = row.get("DELIV_QTY", "").replace(",", "")
                try:
                    quantity = int(float(delivery))
                except ValueError:
                    continue
                if symbol:
                    records[symbol] = DeliveryRecord(symbol, quantity)
        return DeliverySession(trading_date, records)
