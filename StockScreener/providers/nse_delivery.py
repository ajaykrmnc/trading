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

    def latest_sessions(self, as_of, count):
        if count < 1:
            raise ValueError("Delivery session count must be positive")
        found = []
        candidate = as_of
        self._report_progress(0, count)
        # Two calendar days per requested trading session leaves ample room for
        # weekends, exchange holidays, and a not-yet-published current file.
        maximum_calendar_days = max(self.lookback_days + 1, count * 2)
        for _ in range(maximum_calendar_days):
            if candidate.weekday() < 5:
                path = self._download(candidate)
                if path is not None:
                    found.append(self._read(candidate, path))
                    if len(found) % 10 == 0 or len(found) == count:
                        self._report_progress(len(found), count, candidate)
                    if len(found) == count:
                        return found
            candidate -= timedelta(days=1)
        raise RuntimeError(
            f"Latest {count} NSE delivery sessions were not found"
        )

    def latest_two_sessions(self, as_of):
        """Backward-compatible convenience wrapper."""
        return tuple(self.latest_sessions(as_of, 2))

    @staticmethod
    def _report_progress(completed, total, trading_date=None):
        percent = completed * 100 // total
        date_suffix = (
            f"; reached {trading_date.isoformat()}" if trading_date else ""
        )
        print(
            f"Loading NSE delivery sessions: {completed}/{total} "
            f"({percent}%){date_suffix}",
            flush=True,
        )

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
