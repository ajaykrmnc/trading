#!/usr/bin/env python3
"""Run an extensible daily stock-screening strategy with Kite market data."""

import argparse
import sys
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from StockScreener.application import DailyScreeningService
from StockScreener.infrastructure.http import HttpError, UrllibHttpClient
from StockScreener.outputs import CsvMarkdownOutput
from StockScreener.providers.kite import KiteMarketDataProvider
from StockScreener.providers.nse_delivery import NseDeliveryDataProvider
from StockScreener.strategies.delivery_average_spike import (
    DeliveryAverageSpikeStrategy,
)
from StockScreener.strategies.delivery_momentum import DeliveryMomentumStrategy
from StockScreener.strategies.delivery_momentum.strategy import (
    StrategyConfigurationError,
)

ROOT = Path(__file__).resolve().parent
REPOSITORY_ROOT = ROOT.parent
DEFAULT_ENV = REPOSITORY_ROOT / "KiteCallbackTest" / ".env"
DEFAULT_CACHE = ROOT / "cache"
DEFAULT_OUTPUT = ROOT / "screening-output"
DEFAULT_STRATEGY_CONFIG = ROOT / "strategies" / "delivery_momentum" / "config.json"
AVERAGE_SPIKE_CONFIG = (
    ROOT / "strategies" / "delivery_average_spike" / "config.json"
)
TIMEZONE_NAME = "Asia/Kolkata"
TIMEZONE = ZoneInfo(TIMEZONE_NAME)
USER_AGENT = "kite-delivery-momentum-research-screener/2.0"


def load_dotenv(path):
    if not path.is_file():
        raise RuntimeError(f"Credential file not found: {path}")
    values = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip("\"'")
    return values


def parse_date(value):
    try:
        return date.fromisoformat(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError(str(error))


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--strategy",
        choices=["delivery-momentum", "delivery-average-spike"],
        default="delivery-momentum",
        help="screening strategy to execute",
    )
    parser.add_argument(
        "--as-of",
        type=parse_date,
        default=datetime.now(TIMEZONE).date(),
        help="latest Indian date to consider (default: today in Asia/Kolkata)",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help="strategy config (defaults to the selected strategy's config)",
    )
    parser.add_argument("--env", type=Path, default=DEFAULT_ENV)
    parser.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--history-delay", type=float, default=0.36)
    parser.add_argument("--nse-lookback-days", type=int, default=15)
    return parser


def build_service(args):
    credentials = load_dotenv(args.env)
    http_client = UrllibHttpClient()
    market_data = KiteMarketDataProvider(
        http_client=http_client,
        api_key=credentials.get("KITE_API_KEY", ""),
        access_token=credentials.get("KITE_ACCESS_TOKEN", ""),
        cache_dir=args.cache_dir,
        user_agent=USER_AGENT,
        history_delay=args.history_delay,
    )
    delivery_data = NseDeliveryDataProvider(
        http_client=http_client,
        cache_dir=args.cache_dir,
        user_agent=USER_AGENT,
        lookback_days=args.nse_lookback_days,
    )
    if args.strategy == "delivery-momentum":
        strategy = DeliveryMomentumStrategy.from_file(
            args.config or DEFAULT_STRATEGY_CONFIG
        )
    elif args.strategy == "delivery-average-spike":
        strategy = DeliveryAverageSpikeStrategy.from_file(
            args.config or AVERAGE_SPIKE_CONFIG
        )
    else:
        raise RuntimeError(f"Unsupported strategy: {args.strategy}")
    output = CsvMarkdownOutput(args.output_dir)
    return DailyScreeningService(
        delivery_provider=delivery_data,
        market_data_provider=market_data,
        strategy=strategy,
        output=output,
        timezone=TIMEZONE,
        timezone_name=TIMEZONE_NAME,
    )


def main():
    args = build_parser().parse_args()
    try:
        service = build_service(args)
        result, paths = service.run(args.as_of)
    except (RuntimeError, HttpError, StrategyConfigurationError) as error:
        print(f"Screening failed: {error}", file=sys.stderr)
        return 1

    print(
        f"Using completed NSE sessions {result.current_session.isoformat()} and {result.previous_session.isoformat()}."
    )
    print(f"Final candidates: {len(result.candidates)}")
    print(f"CSV: {paths[0]}")
    print(f"Report: {paths[1]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
