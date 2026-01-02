"""
Trading-specific configuration management.

Provides type-safe access to trading parameters with validation.
"""

from datetime import time
from decimal import Decimal
from typing import Optional

from .config_manager import get_config


class TradingConfig:
    """
    Trading configuration with type-safe access and validation.

    Centralizes all trading-related parameters for easy access.
    """

    @property
    def trading_start_time(self) -> time:
        """Get trading session start time (IST)."""
        time_str = get_config('TRADING_START_TIME', '09:30:00', 'STRING')
        hour, minute, second = map(int, time_str.split(':'))
        return time(hour, minute, second)

    @property
    def trading_end_time(self) -> time:
        """Get trading session end time (IST)."""
        time_str = get_config('TRADING_END_TIME', '15:30:00', 'STRING')
        hour, minute, second = map(int, time_str.split(':'))
        return time(hour, minute, second)

    @property
    def square_off_time(self) -> time:
        """Get forced square-off time (IST)."""
        time_str = get_config('SQUARE_OFF_TIME', '15:20:00', 'STRING')
        hour, minute, second = map(int, time_str.split(':'))
        return time(hour, minute, second)

    @property
    def slippage_percentage(self) -> float:
        """Get expected slippage percentage."""
        return get_config('SLIPPAGE_PCT', 0.0005, 'DECIMAL')

    @property
    def brokerage_per_order(self) -> Decimal:
        """Get brokerage cost per order (INR)."""
        return Decimal(str(get_config('BROKERAGE_PER_ORDER', 20.0, 'DECIMAL')))

    @property
    def strategy_enabled(self) -> bool:
        """Check if strategy execution is enabled."""
        return get_config('STRATEGY_ENABLED', True, 'BOOLEAN')

    @property
    def vwap_deviation_threshold(self) -> float:
        """Get VWAP deviation threshold for entry signals (%)."""
        return get_config('VWAP_DEVIATION_THRESHOLD', 1.0, 'DECIMAL')

    @property
    def volume_multiplier_threshold(self) -> float:
        """Get volume multiplier threshold for entry signals."""
        return get_config('VOLUME_MULTIPLIER_THRESHOLD', 1.5, 'DECIMAL')

    @property
    def stop_loss_percentage(self) -> float:
        """Get stop loss percentage below entry price."""
        return get_config('STOP_LOSS_PCT', 0.5, 'DECIMAL')

    @property
    def target_percentage(self) -> float:
        """Get target percentage above entry price (usually VWAP)."""
        return get_config('TARGET_PCT', 0.0, 'DECIMAL')  # Target at VWAP (0% above entry)

    def is_trading_time(self, current_time: time) -> bool:
        """
        Check if current time is within trading hours.

        Args:
            current_time: Current time to check

        Returns:
            bool: True if within trading hours
        """
        return self.trading_start_time <= current_time <= self.trading_end_time

    def is_square_off_time(self, current_time: time) -> bool:
        """
        Check if current time is at or after square-off time.

        Args:
            current_time: Current time to check

        Returns:
            bool: True if at or after square-off time
        """
        return current_time >= self.square_off_time

    def calculate_brokerage_cost(self, entry_cost: Decimal, exit_cost: Decimal) -> Decimal:
        """
        Calculate total brokerage cost for a complete trade.

        Args:
            entry_cost: Cost of entry order (price * quantity)
            exit_cost: Cost of exit order (price * quantity)

        Returns:
            Decimal: Total brokerage cost
        """
        # Brokerage on both entry and exit
        return self.brokerage_per_order * 2

    def calculate_slippage_cost(self, trade_value: Decimal) -> Decimal:
        """
        Calculate expected slippage cost.

        Args:
            trade_value: Total trade value (price * quantity)

        Returns:
            Decimal: Expected slippage cost
        """
        return trade_value * Decimal(str(self.slippage_percentage))

    def calculate_total_costs(self, entry_value: Decimal, exit_value: Decimal) -> Decimal:
        """
        Calculate total trading costs including brokerage and slippage.

        Args:
            entry_value: Entry trade value
            exit_value: Exit trade value

        Returns:
            Decimal: Total costs
        """
        brokerage = self.calculate_brokerage_cost(entry_value, exit_value)
        slippage_entry = self.calculate_slippage_cost(entry_value)
        slippage_exit = self.calculate_slippage_cost(exit_value)

        return brokerage + slippage_entry + slippage_exit

    def validate_entry_signal(
        self,
        price: Decimal,
        vwap: Decimal,
        volume: int,
        avg_volume: int,
        current_time: time
    ) -> tuple[bool, str]:
        """
        Validate if conditions are met for entry signal.

        Args:
            price: Current price
            vwap: Volume Weighted Average Price
            volume: Current volume
            avg_volume: Average volume
            current_time: Current time

        Returns:
            tuple[bool, str]: (is_valid, reason)
        """
        # Check trading hours
        if not self.is_trading_time(current_time):
            return False, "Outside trading hours"

        # Check VWAP deviation
        deviation_pct = float((price - vwap) / vwap * 100)
        if deviation_pct > -self.vwap_deviation_threshold:
            return False, f"Price deviation {deviation_pct:.2f}% not below threshold {-self.vwap_deviation_threshold}%"

        # Check volume
        volume_multiplier = volume / avg_volume if avg_volume > 0 else 0
        if volume_multiplier < self.volume_multiplier_threshold:
            return False, f"Volume multiplier {volume_multiplier:.2f} below threshold {self.volume_multiplier_threshold}"

        return True, "Entry conditions satisfied"

    def get_strategy_parameters(self) -> dict:
        """
        Get all strategy parameters as a dictionary.

        Returns:
            dict: Strategy parameters
        """
        return {
            'vwap_deviation_threshold': self.vwap_deviation_threshold,
            'volume_multiplier_threshold': self.volume_multiplier_threshold,
            'stop_loss_percentage': self.stop_loss_percentage,
            'target_percentage': self.target_percentage,
            'slippage_percentage': self.slippage_percentage,
            'trading_start_time': self.trading_start_time.strftime('%H:%M:%S'),
            'trading_end_time': self.trading_end_time.strftime('%H:%M:%S'),
            'square_off_time': self.square_off_time.strftime('%H:%M:%S'),
            'strategy_enabled': self.strategy_enabled
        }


# Global trading configuration instance
trading_config = TradingConfig()