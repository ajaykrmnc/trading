from __future__ import annotations

from dataclasses import dataclass

from StockScreener.core.models import ScreenCandidate


@dataclass(frozen=True)
class ScreeningResult:
    strategy_name: str
    current_session: object
    previous_session: object
    raw_delivery_passes: int
    mapped_symbols: int
    candidates: list[ScreenCandidate]
    exclusions: dict[str, int]
    generated_at: object
    timezone_name: str
