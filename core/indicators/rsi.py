"""
RSI (Relative Strength Index) Indicator

The RSI is a momentum oscillator that measures the speed and magnitude of recent price changes
to evaluate overbought or oversold conditions in the price of a stock or other asset.

RSI values range from 0 to 100:
- Values above 70 typically indicate overbought conditions
- Values below 30 typically indicate oversold conditions
- Values around 50 indicate neutral momentum

This implementation uses the standard 14-period RSI calculation.
"""

import logging
from collections import deque
from typing import Optional, List


class RSICalculator:
    """
    Calculates the Relative Strength Index (RSI) for price data.

    The RSI is calculated using the following formula:
    RSI = 100 - (100 / (1 + RS))
    where RS = Average Gain / Average Loss over the specified period
    """

    def __init__(self, period: int = 14):
        """
        Initialize RSI calculator.

        Args:
            period: The number of periods to use for RSI calculation (default: 14)
        """
        self.period = period
        self.logger = logging.getLogger(__name__)

        # Store price changes
        self.price_changes: deque = deque(maxlen=period)
        self.gains: deque = deque(maxlen=period)
        self.losses: deque = deque(maxlen=period)

        # Store previous price for change calculation
        self.previous_price: Optional[float] = None

        # Current RSI value
        self.current_rsi: Optional[float] = None

        # Smoothed averages for more accurate RSI
        self.avg_gain: Optional[float] = None
        self.avg_loss: Optional[float] = None

        self.logger.info(f"RSI Calculator initialized with period: {period}")

    def update(self, price: float) -> Optional[float]:
        """
        Update RSI with new price data.

        Args:
            price: Current price

        Returns:
            Current RSI value if enough data is available, None otherwise
        """
        if self.previous_price is not None:
            # Calculate price change
            change = price - self.previous_price
            self.price_changes.append(change)

            # Separate gains and losses
            gain = max(0, change)
            loss = max(0, -change)

            self.gains.append(gain)
            self.losses.append(loss)

            # Calculate RSI when we have enough data
            if len(self.price_changes) >= self.period:
                self.current_rsi = self._calculate_rsi()

        self.previous_price = price
        return self.current_rsi

    def _calculate_rsi(self) -> float:
        """
        Calculate the RSI value using the smoothed average method.

        Returns:
            RSI value between 0 and 100
        """
        if len(self.gains) < self.period or len(self.losses) < self.period:
            return 50.0  # Return neutral RSI if insufficient data

        # Use smoothed averages (more accurate than simple averages)
        if self.avg_gain is None or self.avg_loss is None:
            # Initial calculation - use simple average
            self.avg_gain = sum(self.gains) / self.period
            self.avg_loss = sum(self.losses) / self.period
        else:
            # Smoothed calculation (Wilder's smoothing method)
            current_gain = self.gains[-1]
            current_loss = self.losses[-1]

            self.avg_gain = ((self.avg_gain * (self.period - 1)) + current_gain) / self.period
            self.avg_loss = ((self.avg_loss * (self.period - 1)) + current_loss) / self.period

        # Avoid division by zero
        if self.avg_loss == 0:
            return 100.0  # All gains, no losses

        # Calculate RS and RSI
        rs = self.avg_gain / self.avg_loss
        rsi = 100 - (100 / (1 + rs))

        return rsi

    def get_value(self) -> Optional[float]:
        """
        Get the current RSI value.

        Returns:
            Current RSI value if available, None otherwise
        """
        return self.current_rsi

    def is_ready(self) -> bool:
        """
        Check if the RSI calculator has enough data to provide reliable values.

        Returns:
            True if RSI is ready, False otherwise
        """
        return len(self.price_changes) >= self.period

    def is_overbought(self, threshold: float = 70.0) -> bool:
        """
        Check if RSI indicates overbought conditions.

        Args:
            threshold: RSI threshold for overbought condition (default: 70)

        Returns:
            True if RSI is above threshold, False otherwise
        """
        if self.current_rsi is None:
            return False
        return self.current_rsi > threshold

    def is_oversold(self, threshold: float = 30.0) -> bool:
        """
        Check if RSI indicates oversold conditions.

        Args:
            threshold: RSI threshold for oversold condition (default: 30)

        Returns:
            True if RSI is below threshold, False otherwise
        """
        if self.current_rsi is None:
            return False
        return self.current_rsi < threshold

    def get_signal_strength(self) -> str:
        """
        Get a descriptive signal strength based on RSI value.

        Returns:
            String describing the signal strength
        """
        if self.current_rsi is None:
            return "NO_DATA"

        if self.current_rsi >= 80:
            return "STRONG_OVERBOUGHT"
        elif self.current_rsi >= 70:
            return "OVERBOUGHT"
        elif self.current_rsi >= 60:
            return "BULLISH"
        elif self.current_rsi >= 40:
            return "NEUTRAL"
        elif self.current_rsi >= 30:
            return "BEARISH"
        elif self.current_rsi >= 20:
            return "OVERSOLD"
        else:
            return "STRONG_OVERSOLD"

    def get_history(self, length: int = 10) -> List[float]:
        """
        Get historical RSI values.

        Args:
            length: Number of historical values to return

        Returns:
            List of recent RSI values
        """
        # Note: This is a simplified implementation
        # In a full implementation, you'd store historical RSI values
        if self.current_rsi is not None:
            return [self.current_rsi]
        return []

    def reset(self):
        """Reset the RSI calculator to initial state."""
        self.price_changes.clear()
        self.gains.clear()
        self.losses.clear()
        self.previous_price = None
        self.current_rsi = None
        self.avg_gain = None
        self.avg_loss = None
        self.logger.info("RSI Calculator reset")

    def get_debug_info(self) -> dict:
        """
        Get debug information about the RSI calculator state.

        Returns:
            Dictionary containing debug information
        """
        return {
            'period': self.period,
            'data_points': len(self.price_changes),
            'is_ready': self.is_ready(),
            'current_rsi': self.current_rsi,
            'avg_gain': self.avg_gain,
            'avg_loss': self.avg_loss,
            'recent_gains': list(self.gains)[-5:] if len(self.gains) > 0 else [],
            'recent_losses': list(self.losses)[-5:] if len(self.losses) > 0 else [],
            'signal_strength': self.get_signal_strength()
        }