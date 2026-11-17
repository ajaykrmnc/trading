from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class DeliveryRecord:
    symbol: str
    quantity: int


@dataclass(frozen=True)
class DeliverySession:
    trading_date: date
    records: dict[str, DeliveryRecord]


@dataclass(frozen=True)
class Candle:
    trading_date: date
    open: float
    high: float
    low: float
    close: float
    volume: int


@dataclass(frozen=True)
class DeliverySignal:
    symbol: str
    current_quantity: int
    previous_quantity: int
    ratio: float


@dataclass(frozen=True)
class DeliveryAverageSignal:
    symbol: str
    current_quantity: int
    average_delivery_126d: float | None
    ratio_to_average_126d: float | None
    average_delivery_252d: float | None
    ratio_to_average_252d: float | None
    delivery_ratio: float
    qualifying_lookbacks: str


@dataclass(frozen=True)
class Instrument:
    symbol: str
    token: int
    name: str
    instrument_type: str


@dataclass(frozen=True)
class ScreenCandidate:
    symbol: str
    current_session: date
    previous_session: date
    delivery_ratio: float
    delivery_quantity: int
    previous_delivery_quantity: int
    close: float
    previous_close: float
    previous_high: float
    previous_low: float
    lookback_high: float
    sma_fast: float
    sma_slow: float
    percent_of_lookback_high: float
    history_sessions: int


@dataclass(frozen=True)
class DeliveryAverageSpikeCandidate:
    symbol: str
    current_session: date
    delivery_quantity: int
    delivery_ratio: float
    average_delivery_126d: float | None
    ratio_to_average_126d: float | None
    average_delivery_252d: float | None
    ratio_to_average_252d: float | None
    qualifying_lookbacks: str


@dataclass(frozen=True)
class Evaluation:
    candidate: ScreenCandidate | None
    reason: str | None

    @property
    def passed(self):
        return self.candidate is not None and self.reason is None
