"""
Indicator manager for coordinated indicator calculations.

Manages VWAP and Volume SMA calculations together for the strategy engine.
Ensures indicators are synchronized and provides unified interface.
"""

from datetime import datetime, date
from typing import Dict, List, Optional

import pandas as pd

from ..models.market_data import MarketData
from .vwap import VWAPCalculator
from .volume_sma import VolumeSMACalculator


class IndicatorManager:
    """
    Coordinated indicator management for VWAP Mean Reversion strategy.

    Manages VWAP and Volume SMA calculations with synchronized updates
    and provides unified interface for strategy signal generation.
    """

    def __init__(self, volume_sma_period: int = 20):
        """
        Initialize indicator manager.

        Args:
            volume_sma_period: Period for Volume SMA calculation
        """
        self.vwap_calculator = VWAPCalculator()
        self.volume_sma_calculator = VolumeSMACalculator(volume_sma_period)
        self.volume_sma_period = volume_sma_period
        self._last_processed_date: Optional[date] = None

    def process_data_point(
        self,
        timestamp: datetime,
        high: float,
        low: float,
        close: float,
        volume: int
    ) -> dict:
        """
        Process single market data point through all indicators.

        Args:
            timestamp: Data timestamp
            high: High price
            low: Low price
            close: Close price
            volume: Volume

        Returns:
            dict: Calculated indicators and derived metrics

        Raises:
            ValueError: If data is invalid
        """
        from decimal import Decimal

        # Convert to Decimal for precise calculations
        high_decimal = Decimal(str(high))
        low_decimal = Decimal(str(low))
        close_decimal = Decimal(str(close))

        # Check if new trading day (reset VWAP if needed)
        current_date = timestamp.date()
        if (self._last_processed_date is not None and
            current_date != self._last_processed_date):
            # New trading day detected - VWAP resets automatically
            pass
        self._last_processed_date = current_date

        # Calculate VWAP
        vwap = self.vwap_calculator.add_data_point(
            timestamp, high_decimal, low_decimal, close_decimal, volume
        )

        # Calculate Volume SMA
        volume_sma = self.volume_sma_calculator.add_volume(timestamp, volume)

        # Calculate derived metrics
        price_deviation_pct = float((close_decimal - vwap) / vwap * 100)

        volume_multiplier = None
        is_high_volume = False
        if volume_sma and volume_sma > 0:
            volume_multiplier = volume / volume_sma
            is_high_volume = volume_multiplier >= 1.5

        # Generate entry signal conditions
        is_below_vwap_threshold = price_deviation_pct <= -1.0  # 1% below VWAP

        return {
            'timestamp': timestamp,
            'close': close,
            'volume': volume,
            'vwap': float(vwap),
            'volume_sma': volume_sma,
            'price_deviation_pct': price_deviation_pct,
            'volume_multiplier': volume_multiplier,
            'is_below_vwap_threshold': is_below_vwap_threshold,
            'is_high_volume': is_high_volume,
            'indicators_ready': volume_sma is not None
        }

    def calculate_indicators_from_data(
        self,
        market_data: List[MarketData]
    ) -> pd.DataFrame:
        """
        Calculate all indicators from market data list.

        Args:
            market_data: List of MarketData objects (sorted by timestamp)

        Returns:
            pd.DataFrame: Complete indicator calculations

        Raises:
            ValueError: If data is empty or invalid
        """
        if not market_data:
            raise ValueError("Market data cannot be empty")

        results = []

        for data in market_data:
            try:
                indicators = self.process_data_point(
                    timestamp=data.timestamp,
                    high=float(data.high),
                    low=float(data.low),
                    close=float(data.close),
                    volume=data.volume
                )

                # Add symbol information
                indicators['symbol'] = data.symbol

                results.append(indicators)

            except ValueError as e:
                print(f"⚠️  Skipping invalid data point at {data.timestamp}: {e}")
                continue

        return pd.DataFrame(results)

    def generate_entry_signals(
        self,
        indicators_df: pd.DataFrame,
        vwap_threshold_pct: float = 1.0,
        volume_threshold_multiplier: float = 1.5
    ) -> pd.DataFrame:
        """
        Generate entry signals based on indicator conditions.

        Args:
            indicators_df: DataFrame with calculated indicators
            vwap_threshold_pct: VWAP deviation threshold (%)
            volume_threshold_multiplier: Volume multiplier threshold

        Returns:
            pd.DataFrame: DataFrame with entry signals
        """
        df = indicators_df.copy()

        # Entry signal conditions
        df['vwap_condition'] = df['price_deviation_pct'] <= -vwap_threshold_pct
        df['volume_condition'] = (
            (df['volume_multiplier'].notna()) &
            (df['volume_multiplier'] >= volume_threshold_multiplier)
        )

        # Combined entry signal
        df['entry_signal'] = (
            df['vwap_condition'] &
            df['volume_condition'] &
            df['indicators_ready']
        )

        # Signal strength classification
        df['signal_strength'] = 'NONE'
        df.loc[df['price_deviation_pct'] <= -2.0, 'signal_strength'] = 'STRONG'
        df.loc[df['price_deviation_pct'] <= -1.0, 'signal_strength'] = 'MODERATE'
        df.loc[df['price_deviation_pct'] >= 1.0, 'signal_strength'] = 'WEAK'

        return df

    def get_current_indicators(self) -> dict:
        """
        Get current state of all indicators.

        Returns:
            dict: Current indicator values and statistics
        """
        return {
            'vwap': {
                'current_value': float(self.vwap_calculator.get_current_vwap())
                    if self.vwap_calculator.get_current_vwap() else None,
                'statistics': self.vwap_calculator.get_statistics()
            },
            'volume_sma': {
                'current_value': self.volume_sma_calculator.get_current_sma(),
                'statistics': self.volume_sma_calculator.get_statistics()
            },
            'last_processed_date': self._last_processed_date.isoformat()
                if self._last_processed_date else None
        }

    def is_ready_for_signals(self) -> bool:
        """
        Check if indicators have sufficient data for signal generation.

        Returns:
            bool: True if ready for reliable signals
        """
        return (
            self.vwap_calculator.get_current_vwap() is not None and
            self.volume_sma_calculator.has_sufficient_data()
        )

    def get_signal_conditions(
        self,
        current_price: float,
        current_volume: int,
        vwap_threshold: float = 1.0,
        volume_threshold: float = 1.5
    ) -> dict:
        """
        Check current signal conditions without processing new data.

        Args:
            current_price: Current market price
            current_volume: Current volume
            vwap_threshold: VWAP deviation threshold (%)
            volume_threshold: Volume multiplier threshold

        Returns:
            dict: Signal conditions analysis
        """
        from decimal import Decimal

        current_vwap = self.vwap_calculator.get_current_vwap()
        if current_vwap is None:
            return {
                'ready': False,
                'reason': 'No VWAP data available'
            }

        current_volume_sma = self.volume_sma_calculator.get_current_sma()
        if current_volume_sma is None:
            return {
                'ready': False,
                'reason': 'No Volume SMA data available'
            }

        # Calculate current conditions
        price_deviation = float((Decimal(str(current_price)) - current_vwap) / current_vwap * 100)
        volume_multiplier = current_volume / current_volume_sma

        vwap_condition = price_deviation <= -vwap_threshold
        volume_condition = volume_multiplier >= volume_threshold

        return {
            'ready': True,
            'current_price': current_price,
            'current_vwap': float(current_vwap),
            'price_deviation_pct': price_deviation,
            'current_volume': current_volume,
            'current_volume_sma': current_volume_sma,
            'volume_multiplier': volume_multiplier,
            'vwap_condition': vwap_condition,
            'volume_condition': volume_condition,
            'entry_signal': vwap_condition and volume_condition,
            'signal_strength': self._get_signal_strength(price_deviation)
        }

    def _get_signal_strength(self, price_deviation_pct: float) -> str:
        """Get signal strength based on price deviation."""
        if price_deviation_pct <= -2.0:
            return 'STRONG'
        elif price_deviation_pct <= -1.0:
            return 'MODERATE'
        elif price_deviation_pct >= 1.0:
            return 'WEAK'
        else:
            return 'NEUTRAL'

    def reset_for_new_day(self) -> None:
        """Reset indicators for new trading day."""
        self.vwap_calculator._reset_state()
        self.volume_sma_calculator.reset()
        self._last_processed_date = None

    def get_detailed_analysis(self) -> dict:
        """
        Get detailed analysis of indicator performance.

        Returns:
            dict: Detailed indicator analysis
        """
        vwap_data = self.vwap_calculator.get_detailed_data()
        volume_data = self.volume_sma_calculator.get_detailed_data()

        return {
            'vwap_analysis': {
                'data_points': len(vwap_data),
                'detailed_data': vwap_data.to_dict('records') if not vwap_data.empty else []
            },
            'volume_sma_analysis': {
                'data_points': len(volume_data),
                'detailed_data': volume_data.to_dict('records') if not volume_data.empty else []
            },
            'readiness': {
                'vwap_ready': self.vwap_calculator.get_current_vwap() is not None,
                'volume_sma_ready': self.volume_sma_calculator.has_sufficient_data(),
                'overall_ready': self.is_ready_for_signals()
            }
        }