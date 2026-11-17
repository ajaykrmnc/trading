from abc import ABC, abstractmethod


class DeliveryDataProvider(ABC):
    @abstractmethod
    def latest_sessions(self, as_of, count):
        """Return newest-first completed delivery sessions."""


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
    delivery_session_count = 2
    requires_market_history = True

    @property
    @abstractmethod
    def name(self):
        """Stable strategy name."""

    @abstractmethod
    def delivery_signals(self, sessions):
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
