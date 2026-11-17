from __future__ import annotations

from dataclasses import dataclass

@dataclass(frozen=True)
class ScreeningResult:
    strategy_name: str
    current_session: object
    previous_session: object
    raw_delivery_passes: int
    mapped_symbols: int
    candidates: list[object]
    exclusions: dict[str, int]
    generated_at: object
    timezone_name: str
