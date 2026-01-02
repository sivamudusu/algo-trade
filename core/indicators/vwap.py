"""
VWAP (Volume Weighted Average Price) calculator.

VWAP is the core indicator for our mean reversion strategy.
It represents the average price weighted by volume over the trading day.

Formula: VWAP = Σ(Price × Volume) / Σ(Volume)
Where Price = (High + Low + Close) / 3 (typical price)
"""

from datetime import datetime, date
from decimal import Decimal
from typing import List, Optional, Tuple

import pandas as pd

from ..models.market_data import MarketData


class VWAPCalculator:
    """
    Volume Weighted Average Price calculator.

    Calculates intraday VWAP for mean reversion strategy signals.
    Resets at market open each day.
    """

    def __init__(self):
        """Initialize VWAP calculator."""
        self._reset_state()

    def _reset_state(self) -> None:
        """Reset calculator state for new trading day."""
        self._cumulative_pv = Decimal('0')  # Price × Volume cumulative
        self._cumulative_volume = Decimal('0')  # Volume cumulative
        self._current_date: Optional[date] = None
        self._data_points: List[dict] = []

    def add_data_point(
        self,
        timestamp: datetime,
        high: Decimal,
        low: Decimal,
        close: Decimal,
        volume: int
    ) -> Decimal:
        """
        Add a new data point and calculate updated VWAP.

        Args:
            timestamp: Data point timestamp
            high: High price
            low: Low price
            close: Close price
            volume: Volume

        Returns:
            Decimal: Updated VWAP value

        Raises:
            ValueError: If volume is zero or prices are invalid
        """
        if volume <= 0:
            raise ValueError("Volume must be positive")

        if any(price <= 0 for price in [high, low, close]):
            raise ValueError("All prices must be positive")

        if high < max(low, close) or low > min(high, close):
            raise ValueError("Invalid OHLC relationship")

        # Check if new trading day
        data_date = timestamp.date()
        if self._current_date is None:
            self._current_date = data_date
        elif data_date != self._current_date:
            # New trading day - reset state
            self._reset_state()
            self._current_date = data_date

        # Calculate typical price (standard VWAP calculation)
        typical_price = (high + low + close) / 3

        # Update cumulative values
        volume_decimal = Decimal(volume)
        price_volume = typical_price * volume_decimal

        self._cumulative_pv += price_volume
        self._cumulative_volume += volume_decimal

        # Calculate current VWAP
        vwap = self._cumulative_pv / self._cumulative_volume

        # Store data point for analysis
        self._data_points.append({
            'timestamp': timestamp,
            'typical_price': float(typical_price),
            'volume': volume,
            'cumulative_pv': float(self._cumulative_pv),
            'cumulative_volume': float(self._cumulative_volume),
            'vwap': float(vwap)
        })

        return vwap

    def calculate_vwap_from_data(self, market_data: List[MarketData]) -> pd.DataFrame:
        """
        Calculate VWAP from a list of market data points.

        Args:
            market_data: List of MarketData objects (sorted by timestamp)

        Returns:
            pd.DataFrame: DataFrame with VWAP calculations

        Raises:
            ValueError: If data is empty or unsorted
        """
        if not market_data:
            raise ValueError("Market data cannot be empty")

        # Verify data is sorted by timestamp
        timestamps = [data.timestamp for data in market_data]
        if timestamps != sorted(timestamps):
            raise ValueError("Market data must be sorted by timestamp")

        results = []

        # Process each data point
        for data in market_data:
            try:
                vwap = self.add_data_point(
                    timestamp=data.timestamp,
                    high=data.high,
                    low=data.low,
                    close=data.close,
                    volume=data.volume
                )

                # Calculate deviation from VWAP
                price_deviation_pct = float((data.close - vwap) / vwap * 100)

                results.append({
                    'timestamp': data.timestamp,
                    'symbol': data.symbol,
                    'close': float(data.close),
                    'volume': data.volume,
                    'vwap': float(vwap),
                    'price_deviation_pct': price_deviation_pct,
                    'cumulative_volume': float(self._cumulative_volume)
                })

            except ValueError as e:
                # Skip invalid data points but log the issue
                print(f"⚠️  Skipping invalid data point at {data.timestamp}: {e}")
                continue

        return pd.DataFrame(results)

    def get_current_vwap(self) -> Optional[Decimal]:
        """
        Get current VWAP value.

        Returns:
            Optional[Decimal]: Current VWAP or None if no data processed
        """
        if self._cumulative_volume == 0:
            return None

        return self._cumulative_pv / self._cumulative_volume

    def get_price_deviation(self, current_price: Decimal) -> Optional[float]:
        """
        Calculate price deviation from current VWAP.

        Args:
            current_price: Current market price

        Returns:
            Optional[float]: Deviation percentage or None if no VWAP available
        """
        current_vwap = self.get_current_vwap()
        if current_vwap is None:
            return None

        return float((current_price - current_vwap) / current_vwap * 100)

    def is_below_vwap_threshold(
        self,
        current_price: Decimal,
        threshold_pct: float = 1.0
    ) -> bool:
        """
        Check if price is below VWAP by threshold percentage.

        Args:
            current_price: Current market price
            threshold_pct: Threshold percentage (default 1.0%)

        Returns:
            bool: True if price is below VWAP by threshold
        """
        deviation = self.get_price_deviation(current_price)
        if deviation is None:
            return False

        return deviation <= -threshold_pct

    def get_statistics(self) -> dict:
        """
        Get VWAP calculation statistics.

        Returns:
            dict: Statistics about current VWAP calculation
        """
        current_vwap = self.get_current_vwap()

        return {
            'current_vwap': float(current_vwap) if current_vwap else None,
            'cumulative_volume': float(self._cumulative_volume),
            'data_points_count': len(self._data_points),
            'trading_date': self._current_date.isoformat() if self._current_date else None,
            'calculation_active': current_vwap is not None
        }

    def get_detailed_data(self) -> pd.DataFrame:
        """
        Get detailed VWAP calculation data for analysis.

        Returns:
            pd.DataFrame: Detailed calculation data
        """
        return pd.DataFrame(self._data_points)

    @staticmethod
    def validate_intraday_reset(timestamps: List[datetime]) -> bool:
        """
        Validate that VWAP calculation should reset for new trading day.

        Args:
            timestamps: List of timestamps to check

        Returns:
            bool: True if reset is needed (spans multiple trading days)
        """
        if len(timestamps) < 2:
            return False

        dates = {ts.date() for ts in timestamps}
        return len(dates) > 1

    @staticmethod
    def calculate_multiple_symbols(
        market_data_dict: dict[str, List[MarketData]]
    ) -> dict[str, pd.DataFrame]:
        """
        Calculate VWAP for multiple symbols.

        Args:
            market_data_dict: Dictionary of symbol -> market data list

        Returns:
            dict: Dictionary of symbol -> VWAP DataFrame
        """
        results = {}

        for symbol, data in market_data_dict.items():
            calculator = VWAPCalculator()
            try:
                vwap_df = calculator.calculate_vwap_from_data(data)
                results[symbol] = vwap_df
            except ValueError as e:
                print(f"⚠️  Failed to calculate VWAP for {symbol}: {e}")
                results[symbol] = pd.DataFrame()

        return results