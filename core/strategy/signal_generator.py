"""
Signal generation for VWAP Mean Reversion strategy.

Generates entry and exit signals based on:
- VWAP deviation thresholds
- Volume conditions
- Time window constraints
- Risk management rules
"""

from datetime import time, datetime
from enum import Enum
from typing import Dict, Optional, Tuple

from ..config import TradingConfig
from ..indicators import IndicatorManager


class SignalType(str, Enum):
    """Signal type enumeration."""
    NO_SIGNAL = "NO_SIGNAL"
    ENTRY_LONG = "ENTRY_LONG"
    ENTRY_SHORT = "ENTRY_SHORT"
    EXIT_TARGET = "EXIT_TARGET"
    EXIT_STOP_LOSS = "EXIT_STOP_LOSS"
    EXIT_TIME = "EXIT_TIME"
    HALT_SYSTEM = "HALT_SYSTEM"


class SignalStrength(str, Enum):
    """Signal strength enumeration."""
    NONE = "NONE"
    WEAK = "WEAK"
    MODERATE = "MODERATE"
    STRONG = "STRONG"


class SignalGenerator:
    """
    Signal generator for VWAP Mean Reversion strategy.

    Generates trading signals based on indicator analysis and
    trading configuration parameters.
    """

    def __init__(self, trading_config: Optional[TradingConfig] = None):
        """
        Initialize signal generator.

        Args:
            trading_config: Trading configuration (uses default if None)
        """
        self.trading_config = trading_config or TradingConfig()

    def generate_entry_signal(
        self,
        indicator_manager: IndicatorManager,
        current_price: float,
        current_volume: int,
        current_time: time,
        position_open: bool = False
    ) -> Dict:
        """
        Generate entry signal based on current market conditions.

        Args:
            indicator_manager: Indicator manager with current calculations
            current_price: Current market price
            current_volume: Current volume
            current_time: Current time
            position_open: Whether a position is already open

        Returns:
            Dict: Signal analysis with type, strength, and reasoning
        """
        # Base signal structure
        signal = {
            'signal_type': SignalType.NO_SIGNAL,
            'signal_strength': SignalStrength.NONE,
            'confidence': 0.0,
            'reasoning': [],
            'conditions_met': {},
            'current_conditions': {}
        }

        # Check if strategy is enabled
        if not self.trading_config.strategy_enabled:
            signal['reasoning'].append("Strategy execution disabled in configuration")
            return signal

        # Check if position already open (MVP: only one position at a time)
        if position_open:
            signal['reasoning'].append("Position already open - MVP allows only one position")
            return signal

        # Check trading time window
        if not self.trading_config.is_trading_time(current_time):
            signal['reasoning'].append(f"Outside trading hours ({self.trading_config.trading_start_time} - {self.trading_config.trading_end_time})")
            return signal

        # Get current indicator conditions
        conditions = indicator_manager.get_signal_conditions(
            current_price=current_price,
            current_volume=current_volume,
            vwap_threshold=self.trading_config.vwap_deviation_threshold,
            volume_threshold=self.trading_config.volume_multiplier_threshold
        )

        signal['current_conditions'] = conditions

        if not conditions['ready']:
            signal['reasoning'].append(f"Indicators not ready: {conditions.get('reason', 'Unknown')}")
            return signal

        # Evaluate entry conditions
        vwap_condition = conditions['vwap_condition']
        volume_condition = conditions['volume_condition']

        signal['conditions_met'] = {
            'vwap_deviation': vwap_condition,
            'high_volume': volume_condition,
            'trading_time': True,
            'no_position': not position_open,
            'strategy_enabled': True
        }

        # Generate signal if all conditions met
        if vwap_condition and volume_condition:
            signal['signal_type'] = SignalType.ENTRY_LONG
            signal['signal_strength'] = self._map_signal_strength(conditions['signal_strength'])
            signal['confidence'] = self._calculate_confidence(conditions)
            
            # Add price data for execution engine
            signal['entry_price'] = current_price
            signal['stop_loss_price'] = current_price * (1 - self.trading_config.stop_loss_percentage / 100)

            signal['reasoning'].append(f"Price {conditions['price_deviation_pct']:.2f}% below VWAP")
            signal['reasoning'].append(f"Volume {conditions['volume_multiplier']:.2f}x above average")
            signal['reasoning'].append("All entry conditions satisfied")

        else:
            # Explain why no signal generated
            if not vwap_condition:
                signal['reasoning'].append(
                    f"VWAP condition not met: price deviation {conditions['price_deviation_pct']:.2f}% "
                    f"(need ≤ -{self.trading_config.vwap_deviation_threshold}%)"
                )

            if not volume_condition:
                signal['reasoning'].append(
                    f"Volume condition not met: volume multiplier {conditions['volume_multiplier']:.2f} "
                    f"(need ≥ {self.trading_config.volume_multiplier_threshold})"
                )

        return signal

    def generate_exit_signal(
        self,
        current_price: float,
        entry_price: float,
        vwap_price: float,
        current_time: time,
        stop_loss_price: float,
        target_price: Optional[float] = None
    ) -> Dict:
        """
        Generate exit signal for open position.

        Args:
            current_price: Current market price
            entry_price: Position entry price
            vwap_price: Current VWAP price
            current_time: Current time
            stop_loss_price: Stop loss price
            target_price: Target price (optional)

        Returns:
            Dict: Exit signal analysis
        """
        signal = {
            'signal_type': SignalType.NO_SIGNAL,
            'signal_strength': SignalStrength.MODERATE,
            'confidence': 0.0,
            'reasoning': [],
            'exit_price': current_price,
            'exit_conditions': {}
        }

        # Check time-based exit (highest priority)
        if self.trading_config.is_square_off_time(current_time):
            signal['signal_type'] = SignalType.EXIT_TIME
            signal['confidence'] = 1.0
            signal['reasoning'].append(f"Forced square-off time reached ({self.trading_config.square_off_time})")
            signal['exit_conditions']['time_exit'] = True
            return signal

        # Check stop-loss (second highest priority)
        if current_price <= stop_loss_price:
            signal['signal_type'] = SignalType.EXIT_STOP_LOSS
            signal['confidence'] = 1.0
            pnl_pct = ((current_price - entry_price) / entry_price) * 100
            signal['reasoning'].append(f"Stop-loss triggered: price {current_price} ≤ stop {stop_loss_price}")
            signal['reasoning'].append(f"Position PnL: {pnl_pct:.2f}%")
            signal['exit_conditions']['stop_loss'] = True
            return signal

        # Check target (VWAP mean reversion target)
        target_exit_price = target_price or vwap_price

        if current_price >= target_exit_price:
            signal['signal_type'] = SignalType.EXIT_TARGET
            signal['confidence'] = 0.9
            pnl_pct = ((current_price - entry_price) / entry_price) * 100
            signal['reasoning'].append(f"Target reached: price {current_price} ≥ target {target_exit_price}")
            signal['reasoning'].append(f"Position PnL: {pnl_pct:.2f}%")
            signal['exit_conditions']['target_hit'] = True
            return signal

        # No exit signal
        signal['reasoning'].append("No exit conditions met")
        signal['exit_conditions'] = {
            'time_exit': False,
            'stop_loss': False,
            'target_hit': False
        }

        return signal

    def validate_signal_timing(self, signal_time: datetime) -> Tuple[bool, str]:
        """
        Validate signal timing constraints.

        Args:
            signal_time: Time when signal was generated

        Returns:
            Tuple[bool, str]: (is_valid, reason)
        """
        signal_time_only = signal_time.time()

        # Check if within trading hours
        if not self.trading_config.is_trading_time(signal_time_only):
            return False, f"Signal time {signal_time_only} outside trading hours"

        # Check if not too close to square-off
        if self.trading_config.is_square_off_time(signal_time_only):
            return False, f"Signal time {signal_time_only} too close to square-off"

        # Additional timing validations can be added here
        return True, "Signal timing valid"

    def _map_signal_strength(self, indicator_strength: str) -> SignalStrength:
        """Map indicator strength to signal strength."""
        mapping = {
            'STRONG': SignalStrength.STRONG,
            'MODERATE': SignalStrength.MODERATE,
            'WEAK': SignalStrength.WEAK,
            'NEUTRAL': SignalStrength.NONE,
            'NONE': SignalStrength.NONE
        }
        return mapping.get(indicator_strength, SignalStrength.NONE)

    def _calculate_confidence(self, conditions: Dict) -> float:
        """
        Calculate signal confidence based on conditions.

        Args:
            conditions: Current market conditions

        Returns:
            float: Confidence score (0.0 - 1.0)
        """
        base_confidence = 0.7

        # Adjust based on VWAP deviation strength
        deviation = abs(conditions['price_deviation_pct'])
        if deviation >= 2.0:
            base_confidence += 0.2  # Strong deviation
        elif deviation >= 1.5:
            base_confidence += 0.1  # Moderate deviation

        # Adjust based on volume strength
        volume_multiplier = conditions.get('volume_multiplier', 1.0)
        if volume_multiplier >= 2.0:
            base_confidence += 0.1  # Very high volume
        elif volume_multiplier >= 1.75:
            base_confidence += 0.05  # High volume

        # Cap at 1.0
        return min(base_confidence, 1.0)

    def get_signal_summary(self, signal: Dict) -> str:
        """
        Get human-readable signal summary.

        Args:
            signal: Signal dictionary

        Returns:
            str: Formatted signal summary
        """
        signal_type = signal['signal_type']
        strength = signal['signal_strength']
        confidence = signal['confidence']

        if signal_type == SignalType.NO_SIGNAL:
            return "No signal generated"

        summary = f"{signal_type.value} ({strength.value}, confidence: {confidence:.1%})"

        if signal['reasoning']:
            summary += f" - {'; '.join(signal['reasoning'])}"

        return summary

    def process_market_data(self, market_data) -> Dict:
        """
        Process incoming market data and generate trading signal.

        Args:
            market_data: Market data object with OHLCV information

        Returns:
            Dict: Trading signal with type, strength, and reasoning
        """
        try:
            from ..indicators import IndicatorManager
            from datetime import datetime

            # Create indicator manager for analysis
            indicator_manager = IndicatorManager()

            # For MVP, create a simple signal based on price movement
            # In future versions, this would use more sophisticated analysis
            signal = {
                'signal_type': 'HOLD',  # Default to hold
                'signal_strength': 'NONE',
                'confidence': 0.0,
                'reasoning': ['Processing market data'],
                'market_price': float(market_data.close),
                'volume': market_data.volume,
                'timestamp': market_data.timestamp
            }

            # Basic signal logic for MVP - can be enhanced later
            # For now, just return a hold signal to prevent errors
            current_time = datetime.now().time()

            # Check if we're in trading hours
            if not self.trading_config.is_trading_time(current_time):
                signal['reasoning'].append("Outside trading hours")
                return signal

            # For MVP, generate entry signals based on simple price analysis
            # This is a placeholder - real strategy would be more sophisticated
            price_change_pct = 0.0  # Would calculate actual price change

            if abs(price_change_pct) < 0.5:  # Small movement
                signal['signal_type'] = 'HOLD'
                signal['reasoning'].append(f"Price stable, no significant movement detected")

            return signal

        except Exception as e:
            # Return safe default signal on error
            return {
                'signal_type': 'HOLD',
                'signal_strength': 'NONE',
                'confidence': 0.0,
                'reasoning': [f'Error processing market data: {str(e)}'],
                'error': str(e)
            }