"""
Market data models for OHLCV data and technical indicators.

These models store historical and real-time market data used by:
- Strategy engine for signal generation
- Backtesting engine for historical simulation
- Risk manager for current market context
"""

from datetime import datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import (
    BigInteger,
    DateTime,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, TimestampMixin


class MarketData(Base, TimestampMixin):
    """
    OHLCV market data for backtesting and real-time analysis.

    This table stores all market data used by the strategy engine.
    Data is normalized to ensure consistency across different sources.
    """

    __tablename__ = "market_data"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    symbol: Mapped[str] = mapped_column(String(20), nullable=False)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    timeframe: Mapped[str] = mapped_column(
        String(10), nullable=False, default="5m"
    )  # 5m, 1h, 1d

    # OHLCV data
    open: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    high: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    low: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    close: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    volume: Mapped[int] = mapped_column(BigInteger, nullable=False)

    # Constraints
    __table_args__ = (
        UniqueConstraint("symbol", "timestamp", "timeframe"),
        Index("idx_market_data_symbol_time", "symbol", "timestamp"),
        Index("idx_market_data_timeframe", "timeframe", "timestamp"),
    )

    def __repr__(self) -> str:
        return (
            f"<MarketData({self.symbol}, {self.timestamp}, "
            f"O:{self.open}, H:{self.high}, L:{self.low}, C:{self.close}, "
            f"V:{self.volume})>"
        )

    @property
    def ohlc_dict(self) -> dict:
        """Return OHLC data as dictionary for easy consumption."""
        return {
            "open": float(self.open),
            "high": float(self.high),
            "low": float(self.low),
            "close": float(self.close),
        }

    def is_valid_candle(self) -> bool:
        """Validate OHLC data integrity."""
        return (
            self.high >= max(self.open, self.close)
            and self.low <= min(self.open, self.close)
            and all(price > 0 for price in [self.open, self.high, self.low, self.close])
            and self.volume >= 0
        )


class Indicators(Base, TimestampMixin):
    """
    Pre-computed technical indicators for the VWAP Mean Reversion strategy.

    Indicators are calculated and stored to avoid recomputation during
    real-time trading. All indicators are synchronized with market_data
    timestamps.
    """

    __tablename__ = "indicators"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    symbol: Mapped[str] = mapped_column(String(20), nullable=False)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    timeframe: Mapped[str] = mapped_column(
        String(10), nullable=False, default="5m"
    )

    # Strategy-specific indicators
    vwap: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(12, 4), nullable=True
    )  # Volume Weighted Average Price
    volume_sma_20: Mapped[Optional[int]] = mapped_column(
        BigInteger, nullable=True
    )  # 20-period Volume SMA

    # Derived metrics for strategy signals
    price_deviation_pct: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(8, 4), nullable=True
    )  # (Price - VWAP) / VWAP * 100

    # Constraints
    __table_args__ = (
        UniqueConstraint("symbol", "timestamp", "timeframe"),
        Index("idx_indicators_symbol_time", "symbol", "timestamp"),
    )

    def __repr__(self) -> str:
        return (
            f"<Indicators({self.symbol}, {self.timestamp}, "
            f"VWAP:{self.vwap}, Dev:{self.price_deviation_pct}%)>"
        )

    @property
    def is_below_vwap_threshold(self) -> bool:
        """Check if price is below VWAP by strategy threshold (1%)."""
        if self.price_deviation_pct is None:
            return False
        return self.price_deviation_pct <= -1.0  # 1% below VWAP

    @property
    def is_high_volume(self) -> bool:
        """Check if current volume is above average (1.5x SMA)."""
        # This would require current volume data - implementation depends on real-time feed
        # For now, return True as placeholder
        return True

    def get_signal_strength(self) -> str:
        """Return signal strength based on indicator values."""
        if self.price_deviation_pct is None:
            return "NO_DATA"

        if self.price_deviation_pct <= -2.0:
            return "STRONG"
        elif self.price_deviation_pct <= -1.0:
            return "MODERATE"
        elif self.price_deviation_pct >= 1.0:
            return "WEAK"
        else:
            return "NEUTRAL"