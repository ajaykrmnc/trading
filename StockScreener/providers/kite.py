import csv
import json
import time
from datetime import datetime, timedelta
from urllib.parse import urlencode
from urllib.request import Request

from StockScreener.core.interfaces import MarketDataProvider
from StockScreener.core.models import Candle, Instrument

KITE_API_ROOT = "https://api.kite.trade"


def parse_kite_date(timestamp):
    timestamp = timestamp.replace("Z", "+00:00")
    if (
        len(timestamp) >= 5
        and timestamp[-5] in ("+", "-")
        and timestamp[-3] != ":"
    ):
        timestamp = timestamp[:-2] + ":" + timestamp[-2:]
    return datetime.fromisoformat(timestamp).date()


class KiteMarketDataProvider(MarketDataProvider):
    """The only provider allowed to supply instruments and price history."""

    def __init__(
        self,
        http_client,
        api_key,
        access_token,
        cache_dir,
        user_agent,
        history_delay=0.36,
    ):
        if not api_key or not access_token:
            raise RuntimeError(
                "KITE_API_KEY or KITE_ACCESS_TOKEN is missing; complete Kite login"
            )
        self.http_client = http_client
        self.api_key = api_key
        self.access_token = access_token
        self.cache_dir = cache_dir
        self.user_agent = user_agent
        self.history_delay = history_delay
        self._last_history_request = 0.0

    def _request(self, path):
        return Request(
            KITE_API_ROOT + path,
            headers={
                "Authorization": f"token {self.api_key}:{self.access_token}",
                "X-Kite-Version": "3",
                "User-Agent": self.user_agent,
            },
        )

    def verify(self):
        payload = self.http_client.request_json(self._request("/user/profile"))
        if payload.get("status") != "success":
            raise RuntimeError("Kite authentication check failed")

    def instruments(self, cache_date):
        target_dir = self.cache_dir / "kite"
        target_dir.mkdir(parents=True, exist_ok=True)
        target = target_dir / f"nse-instruments-{cache_date.isoformat()}.csv"
        if not target.is_file() or target.stat().st_size < 100:
            target.write_bytes(
                self.http_client.request_bytes(self._request("/instruments/NSE"))
            )

        mapping = {}
        with target.open("r", encoding="utf-8-sig", newline="") as source:
            for row in csv.DictReader(source):
                if (
                    row.get("exchange") == "NSE"
                    and row.get("segment") == "NSE"
                    and row.get("instrument_type") == "EQ"
                ):
                    symbol = row["tradingsymbol"]
                    mapping[symbol] = Instrument(
                        symbol=symbol,
                        token=int(row["instrument_token"]),
                        name=row.get("name", ""),
                        instrument_type=row.get("instrument_type", ""),
                    )
        return mapping

    def history(self, symbol, instrument_token, as_of):
        target_dir = self.cache_dir / "kite" / "history" / as_of.isoformat()
        target_dir.mkdir(parents=True, exist_ok=True)
        target = target_dir / f"{symbol}.json"
        if target.is_file() and target.stat().st_size > 20:
            payload = json.loads(target.read_text(encoding="utf-8"))
        else:
            wait_seconds = self.history_delay - (
                time.monotonic() - self._last_history_request
            )
            if wait_seconds > 0:
                time.sleep(wait_seconds)
            query = urlencode(
                {
                    "from": (as_of - timedelta(days=450)).isoformat(),
                    "to": as_of.isoformat(),
                    "continuous": 0,
                    "oi": 0,
                }
            )
            payload = self.http_client.request_json(
                self._request(
                    f"/instruments/historical/{instrument_token}/day?{query}"
                )
            )
            self._last_history_request = time.monotonic()
            target.write_text(json.dumps(payload), encoding="utf-8")

        if payload.get("status") != "success":
            raise RuntimeError(f"Kite history failed for {symbol}")
        candles = []
        for item in payload.get("data", {}).get("candles", []):
            candles.append(
                Candle(
                    trading_date=parse_kite_date(item[0]),
                    open=float(item[1]),
                    high=float(item[2]),
                    low=float(item[3]),
                    close=float(item[4]),
                    volume=int(item[5]),
                )
            )
        return candles
