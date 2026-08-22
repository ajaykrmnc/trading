from abc import ABC, abstractmethod


class DeliveryDataProvider(ABC):
    @abstractmethod
    def latest_two_sessions(self, as_of):
        """Return (current, previous) completed delivery sessions."""


class MarketDataProvider(ABC):
    @abstractmethod
    def verify(self):
        """Verify provider authentication without exposing credentials."""

    @abstractmethod
    def instruments(self, cache_date):
        """Return a trading-symbol to instrument-token mapping."""

    @abstractmethod
    def history(self, symbol, instrument_token, as_of):
        """Return daily candles through as_of."""


class ScreeningStrategy(ABC):
    @property
    @abstractmethod
    def name(self):
        """Stable strategy name."""

    @abstractmethod
    def delivery_signals(self, current_session, previous_session):
        """Return symbols passing delivery-based preselection."""

    @abstractmethod
    def accepts_instrument(self, instrument):
        """Return whether a Kite instrument belongs in this strategy universe."""

    @abstractmethod
    def evaluate(self, signal, candles, current_session, previous_session):
        """Evaluate the price/technical rules for one delivery signal."""


class ScreeningOutput(ABC):
    @abstractmethod
    def write(self, result):
        """Persist one completed screening result and return output paths."""
