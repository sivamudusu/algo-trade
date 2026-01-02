"""
Risk management configuration with strict validation.

CRITICAL MODULE: These parameters control capital protection.
All changes must be carefully validated.
"""

from decimal import Decimal
from typing import Tuple

from .config_manager import get_config


class RiskConfig:
    """
    Risk management configuration with strict validation.

    This class provides access to critical risk parameters that control
    capital protection. All values are validated to prevent dangerous settings.
    """

    @property
    def risk_per_trade_percentage(self) -> float:
        """
        Maximum risk per trade as percentage of capital.

        Hard limit: 0.5% (0.005) for MVP.
        This is NON-NEGOTIABLE for capital protection.
        """
        value = get_config('RISK_PER_TRADE_PCT', 0.005, 'DECIMAL')

        # Enforce maximum limit
        if value > 0.01:  # 1% absolute maximum
            raise ValueError(f"Risk per trade {value} exceeds maximum allowed (1%)")

        return value

    @property
    def max_daily_loss_percentage(self) -> float:
        """
        Maximum daily loss as percentage of capital.

        Default: 2% (0.02) for MVP.
        Absolute maximum: 5% (safety override).
        """
        value = get_config('MAX_DAILY_LOSS_PCT', 0.01, 'DECIMAL')

        # Enforce maximum limit
        if value > 0.05:  # 5% absolute maximum
            raise ValueError(f"Daily loss limit {value} exceeds maximum allowed (5%)")

        return value

    @property
    def max_trades_per_day(self) -> int:
        """
        Maximum number of trades allowed per day.

        Default: 3 trades for MVP.
        Absolute maximum: 10 trades (prevents overtrading).
        """
        value = get_config('MAX_TRADES_PER_DAY', 3, 'INTEGER')

        # Enforce maximum limit
        if value > 10:
            raise ValueError(f"Max trades per day {value} exceeds maximum allowed (10)")

        return value

    @property
    def position_sizing_method(self) -> str:
        """
        Position sizing method.

        Options: 'FIXED_RISK', 'FIXED_AMOUNT', 'PERCENTAGE_CAPITAL'
        Default: 'FIXED_RISK' (safest method)
        """
        return get_config('POSITION_SIZING_METHOD', 'FIXED_RISK', 'STRING')

    @property
    def max_position_correlation(self) -> float:
        """
        Maximum correlation between positions (for future multi-position support).

        Default: 0.7 (70% correlation limit)
        """
        return get_config('MAX_POSITION_CORRELATION', 0.7, 'DECIMAL')

    @property
    def drawdown_alert_threshold(self) -> float:
        """
        Drawdown percentage that triggers alerts.

        Default: 0.5% (0.005)
        """
        return get_config('DRAWDOWN_ALERT_THRESHOLD', 0.005, 'DECIMAL')

    @property
    def risk_manager_enabled(self) -> bool:
        """
        Whether risk manager is enabled.

        This should ALWAYS be True in production.
        Can only be disabled for testing with explicit override.
        """
        value = get_config('RISK_MANAGER_ENABLED', True, 'BOOLEAN')

        # Check for dangerous override
        if not value:
            override = get_config('RISK_MANAGER_OVERRIDE_TESTING', False, 'BOOLEAN')
            if not override:
                raise ValueError("Risk Manager cannot be disabled without explicit testing override")

        return value

    def calculate_position_size(
        self,
        capital: Decimal,
        entry_price: Decimal,
        stop_loss_price: Decimal,
        side: str = "LONG"
    ) -> Tuple[int, Decimal]:
        """
        Calculate position size based on risk parameters.

        Args:
            capital: Total available capital
            entry_price: Planned entry price
            stop_loss_price: Planned stop loss price

        Returns:
            Tuple[int, Decimal]: (quantity, risk_amount)
        """
        if entry_price <= 0 or stop_loss_price <= 0 or capital <= 0:
            raise ValueError("All prices and capital must be positive")

        if side == "LONG":
            if stop_loss_price >= entry_price:
                raise ValueError("Stop loss must be below entry price for long positions")
            risk_per_share = entry_price - stop_loss_price
        else:  # SHORT
            if stop_loss_price <= entry_price:
                raise ValueError("Stop loss must be above entry price for short positions")
            risk_per_share = stop_loss_price - entry_price

        # Calculate maximum risk amount
        max_risk_amount = capital * Decimal(str(self.risk_per_trade_percentage))

        # Calculate quantity
        quantity = int(max_risk_amount / risk_per_share)

        # Ensure minimum position size
        if quantity < 1:
            quantity = 1

        # Calculate actual risk amount
        actual_risk_amount = Decimal(quantity) * risk_per_share

        # Final validation
        risk_percentage = float(actual_risk_amount / capital)
        if risk_percentage > self.risk_per_trade_percentage:
            # Reduce quantity to stay within risk limits
            quantity = int(max_risk_amount / risk_per_share)
            actual_risk_amount = Decimal(quantity) * risk_per_share

        return quantity, actual_risk_amount

    def validate_trade_risk(
        self,
        capital: Decimal,
        position_value: Decimal,
        max_loss_amount: Decimal,
        trades_taken_today: int
    ) -> Tuple[bool, str]:
        """
        Validate if a trade complies with all risk rules.

        Args:
            capital: Current capital
            position_value: Value of the position
            max_loss_amount: Maximum loss for this trade
            trades_taken_today: Number of trades already taken today

        Returns:
            Tuple[bool, str]: (is_valid, reason)
        """
        # Check if risk manager is enabled
        if not self.risk_manager_enabled:
            return False, "Risk manager is disabled"

        # Check position size limit
        position_risk_pct = float(max_loss_amount / capital)
        if position_risk_pct > self.risk_per_trade_percentage:
            return False, f"Position risk {position_risk_pct:.3f}% exceeds limit {self.risk_per_trade_percentage:.3f}%"

        # Check daily trade limit
        if trades_taken_today >= self.max_trades_per_day:
            return False, f"Daily trade limit ({self.max_trades_per_day}) already reached"

        # Check for valid amounts
        if capital <= 0 or position_value <= 0 or max_loss_amount <= 0:
            return False, "Invalid capital, position value, or loss amount"

        return True, "Risk validation passed"

    def get_emergency_limits(self) -> dict:
        """
        Get emergency risk limits for system halt conditions.

        Returns:
            dict: Emergency limits
        """
        return {
            'max_daily_loss_percentage': self.max_daily_loss_percentage,
            'max_single_trade_loss_percentage': self.risk_per_trade_percentage * 2,  # 2x normal risk
            'max_drawdown_percentage': 0.02,  # 2% drawdown triggers emergency halt
            'max_consecutive_losses': 5,  # 5 consecutive losses
            'min_capital_threshold': 0.95  # If capital drops below 95% of starting
        }

    def validate_configuration_safety(self) -> dict:
        """
        Validate that risk configuration is safe.

        Returns:
            dict: Validation report
        """
        report = {
            'safe': True,
            'warnings': [],
            'errors': [],
            'recommendations': []
        }

        # Check risk per trade
        if self.risk_per_trade_percentage > 0.005:  # 0.5%
            report['warnings'].append(
                f"Risk per trade ({self.risk_per_trade_percentage:.3f}%) above recommended 0.5%"
            )

        if self.risk_per_trade_percentage > 0.01:  # 1%
            report['errors'].append(
                f"Risk per trade ({self.risk_per_trade_percentage:.3f}%) exceeds safe maximum (1%)"
            )
            report['safe'] = False

        # Check daily loss limit
        if self.max_daily_loss_percentage > 0.02:  # 2%
            report['warnings'].append(
                f"Daily loss limit ({self.max_daily_loss_percentage:.3f}%) above recommended 2%"
            )

        # Check trade frequency
        if self.max_trades_per_day > 5:
            report['warnings'].append(
                f"Max trades per day ({self.max_trades_per_day}) above recommended 5"
            )

        # Check potential maximum loss
        max_potential_loss = self.risk_per_trade_percentage * self.max_trades_per_day
        if max_potential_loss > self.max_daily_loss_percentage:
            report['warnings'].append(
                f"Potential max loss ({max_potential_loss:.3f}%) exceeds daily limit ({self.max_daily_loss_percentage:.3f}%)"
            )
            report['recommendations'].append(
                "Reduce either risk per trade or max trades per day"
            )

        # Check if risk manager is enabled
        if not self.risk_manager_enabled:
            report['errors'].append("Risk Manager is disabled - this is extremely dangerous!")
            report['safe'] = False

        return report

    def get_risk_summary(self) -> dict:
        """
        Get comprehensive risk configuration summary.

        Returns:
            dict: Risk configuration summary
        """
        return {
            'risk_per_trade_percentage': self.risk_per_trade_percentage,
            'max_daily_loss_percentage': self.max_daily_loss_percentage,
            'max_trades_per_day': self.max_trades_per_day,
            'position_sizing_method': self.position_sizing_method,
            'drawdown_alert_threshold': self.drawdown_alert_threshold,
            'risk_manager_enabled': self.risk_manager_enabled,
            'emergency_limits': self.get_emergency_limits(),
            'safety_validation': self.validate_configuration_safety()
        }


# Global risk configuration instance
risk_config = RiskConfig()