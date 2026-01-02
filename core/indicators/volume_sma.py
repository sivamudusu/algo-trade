"""
Volume Simple Moving Average calculator.

Volume SMA is used to determine if current volume is above average,
which is a key condition for the VWAP mean reversion strategy entry.
"""

from collections import deque
from datetime import datetime
from typing import List, Optional

import pandas as pd

from ..models.market_data import MarketData


class VolumeSMACalculator:
    """
    Volume Simple Moving Average calculator.

    Calculates rolling simple moving average of volume over specified periods.
    Used to identify high-volume periods for strategy entry signals.
    """

    def __init__(self, period: int = 20):
        """
        Initialize Volume SMA calculator.

        Args:
            period: Number of periods for SMA calculation (default: 20)

        Raises:
            ValueError: If period is less than 1
        """
        if period < 1:
            raise ValueError("Period must be at least 1")

        self.period = period
        self._volumes: deque = deque(maxlen=period)
        self._sum = 0
        self._data_points: List[dict] = []

    def add_volume(self, timestamp: datetime, volume: int) -> Optional[float]:
        """
        Add volume data point and calculate updated SMA.

        Args:
            timestamp: Data point timestamp
            volume: Volume for this period

        Returns:
            Optional[float]: Volume SMA if enough data points, None otherwise

        Raises:
            ValueError: If volume is negative
        """
        if volume < 0:
            raise ValueError("Volume cannot be negative")

        # Handle case where deque is full
        if len(self._volumes) == self.period:
            # Remove oldest volume from sum
            self._sum -= self._volumes[0]

        # Add new volume
        self._volumes.append(volume)
        self._sum += volume

        # Calculate SMA if we have enough data points
        sma = self._sum / len(self._volumes) if len(self._volumes) > 0 else None

        # Store data point for analysis
        self._data_points.append({
            'timestamp': timestamp,
            'volume': volume,
            'volume_sma': sma,
            'periods_count': len(self._volumes),
            'is_complete': len(self._volumes) == self.period
        })

        return sma

    def calculate_sma_from_data(self, market_data: List[MarketData]) -> pd.DataFrame:
        """
        Calculate Volume SMA from market data.

        Args:
            market_data: List of MarketData objects (sorted by timestamp)

        Returns:
            pd.DataFrame: DataFrame with Volume SMA calculations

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

        for data in market_data:
            try:
                volume_sma = self.add_volume(data.timestamp, data.volume)

                # Calculate volume multiplier (current volume vs SMA)
                volume_multiplier = None
                if volume_sma and volume_sma > 0:
                    volume_multiplier = data.volume / volume_sma

                # Determine if volume is above threshold
                is_high_volume = volume_multiplier and volume_multiplier >= 1.5

                results.append({
                    'timestamp': data.timestamp,
                    'symbol': data.symbol,
                    'volume': data.volume,
                    'volume_sma': volume_sma,
                    'volume_multiplier': volume_multiplier,
                    'is_high_volume': is_high_volume,
                    'sma_periods_available': len(self._volumes)
                })

            except ValueError as e:
                print(f"⚠️  Skipping invalid volume data at {data.timestamp}: {e}")
                continue

        return pd.DataFrame(results)

    def get_current_sma(self) -> Optional[float]:
        """
        Get current Volume SMA value.

        Returns:
            Optional[float]: Current SMA or None if insufficient data
        """
        if len(self._volumes) == 0:
            return None

        return self._sum / len(self._volumes)

    def get_volume_multiplier(self, current_volume: int) -> Optional[float]:
        """
        Calculate volume multiplier vs current SMA.

        Args:
            current_volume: Current period volume

        Returns:
            Optional[float]: Volume multiplier or None if no SMA available
        """
        current_sma = self.get_current_sma()
        if current_sma is None or current_sma <= 0:
            return None

        return current_volume / current_sma

    def is_high_volume(
        self,
        current_volume: int,
        threshold_multiplier: float = 1.5
    ) -> bool:
        """
        Check if current volume is above threshold vs SMA.

        Args:
            current_volume: Current period volume
            threshold_multiplier: Multiplier threshold (default: 1.5x)

        Returns:
            bool: True if volume exceeds threshold
        """
        multiplier = self.get_volume_multiplier(current_volume)
        if multiplier is None:
            return False

        return multiplier >= threshold_multiplier

    def has_sufficient_data(self) -> bool:
        """
        Check if calculator has sufficient data points for reliable SMA.

        Returns:
            bool: True if at least half the required periods are available
        """
        return len(self._volumes) >= (self.period // 2)

    def is_sma_complete(self) -> bool:
        """
        Check if SMA calculation has full period data.

        Returns:
            bool: True if all periods are filled
        """
        return len(self._volumes) == self.period

    def get_statistics(self) -> dict:
        """
        Get Volume SMA calculation statistics.

        Returns:
            dict: Statistics about current Volume SMA calculation
        """
        current_sma = self.get_current_sma()

        return {
            'period': self.period,
            'current_sma': current_sma,
            'periods_filled': len(self._volumes),
            'completion_percentage': (len(self._volumes) / self.period) * 100,
            'has_sufficient_data': self.has_sufficient_data(),
            'is_complete': self.is_sma_complete(),
            'data_points_count': len(self._data_points)
        }

    def get_detailed_data(self) -> pd.DataFrame:
        """
        Get detailed Volume SMA calculation data.

        Returns:
            pd.DataFrame: Detailed calculation data
        """
        return pd.DataFrame(self._data_points)

    def reset(self) -> None:
        """Reset calculator state."""
        self._volumes.clear()
        self._sum = 0
        self._data_points.clear()

    @staticmethod
    def calculate_multiple_periods(
        market_data: List[MarketData],
        periods: List[int]
    ) -> dict[int, pd.DataFrame]:
        """
        Calculate Volume SMA for multiple periods.

        Args:
            market_data: List of MarketData objects
            periods: List of periods to calculate

        Returns:
            dict: Dictionary of period -> Volume SMA DataFrame
        """
        results = {}

        for period in periods:
            calculator = VolumeSMACalculator(period)
            try:
                sma_df = calculator.calculate_sma_from_data(market_data)
                results[period] = sma_df
            except ValueError as e:
                print(f"⚠️  Failed to calculate Volume SMA for period {period}: {e}")
                results[period] = pd.DataFrame()

        return results

    @staticmethod
    def find_optimal_period(
        market_data: List[MarketData],
        test_periods: List[int] = [10, 15, 20, 25, 30]
    ) -> int:
        """
        Find optimal SMA period based on volume pattern analysis.

        Args:
            market_data: Historical market data
            test_periods: Periods to test

        Returns:
            int: Optimal period (defaults to 20 if analysis fails)
        """
        try:
            # Calculate SMA for different periods
            sma_results = VolumeSMACalculator.calculate_multiple_periods(
                market_data, test_periods
            )

            # Simple heuristic: choose period with most stable SMA
            # (smallest coefficient of variation)
            best_period = 20  # Default
            best_stability = float('inf')

            for period, df in sma_results.items():
                if df.empty or 'volume_sma' not in df.columns:
                    continue

                sma_values = df['volume_sma'].dropna()
                if len(sma_values) < period // 2:
                    continue

                # Calculate coefficient of variation (std / mean)
                cv = sma_values.std() / sma_values.mean() if sma_values.mean() > 0 else float('inf')

                if cv < best_stability:
                    best_stability = cv
                    best_period = period

            return best_period

        except Exception as e:
            print(f"⚠️  Failed to find optimal period: {e}")
            return 20  # Default fallback