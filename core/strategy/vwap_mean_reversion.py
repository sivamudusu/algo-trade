"""
VWAP Mean Reversion Strategy Implementation.

The core strategy for the algorithmic trading MVP.
Implements mean reversion based on VWAP deviation with volume confirmation.

Strategy Rules:
- Entry: Price ≤ VWAP - 1% AND Volume ≥ 1.5x average AND within trading hours
- Exit: Price reaches VWAP (target) OR Stop-loss (entry - 0.5%) OR time-based square-off
- Risk: Max 0.5% per trade, max 3 trades/day, max 1% daily loss
"""

import logging
from datetime import datetime, time
from decimal import Decimal
from typing import Dict, List, Optional

# Configure logging
logger = logging.getLogger(__name__)

from ..config import TradingConfig, RiskConfig
from ..indicators import IndicatorManager
from ..models.market_data import MarketData
from .signal_generator import SignalGenerator, SignalType


class VWAPMeanReversionStrategy:
    """
    VWAP Mean Reversion strategy implementation.

    This is the core strategy class that orchestrates:
    - Indicator calculations (VWAP, Volume SMA)
    - Signal generation (entry/exit)
    - Risk management integration
    - Strategy state management
    """

    def __init__(
        self,
        volume_sma_period: int = 20,
        trading_config: Optional[TradingConfig] = None,
        risk_config: Optional[RiskConfig] = None
    ):
        """
        Initialize VWAP Mean Reversion strategy.

        Args:
            volume_sma_period: Period for volume SMA calculation
            trading_config: Trading configuration
            risk_config: Risk configuration
        """
        self.trading_config = trading_config or TradingConfig()
        self.risk_config = risk_config or RiskConfig()

        self.indicator_manager = IndicatorManager(volume_sma_period)
        self.signal_generator = SignalGenerator(self.trading_config)

        # Strategy state
        self._strategy_name = "VWAP_MEAN_REVERSION"
        self._is_active = False
        self._current_position: Optional[Dict] = None
        self._daily_stats = self._init_daily_stats()

    def _init_daily_stats(self) -> Dict:
        """Initialize daily statistics tracking."""
        return {
            'trades_count': 0,
            'signals_generated': 0,
            'signals_by_type': {signal_type.value: 0 for signal_type in SignalType},
            'last_signal_time': None,
            'strategy_start_time': None,
            'indicators_ready': False
        }

    def process_market_data(self, market_data: MarketData) -> Dict:
        """
        Process new market data through strategy pipeline.

        Args:
            market_data: New market data point

        Returns:
            Dict: Strategy analysis with signals and state
        """
        result = {
            'timestamp': market_data.timestamp,
            'symbol': market_data.symbol,
            'strategy_active': self._is_active,
            'indicators': {},
            'signal': {},
            'position_status': self._get_position_status(),
            'daily_stats': self._daily_stats.copy()
        }

        try:
            # Process through indicators
            indicators = self.indicator_manager.process_data_point(
                timestamp=market_data.timestamp,
                high=float(market_data.high),
                low=float(market_data.low),
                close=float(market_data.close),
                volume=market_data.volume
            )

            result['indicators'] = indicators

            # Update readiness status
            self._daily_stats['indicators_ready'] = indicators['indicators_ready']

            # Generate signals if strategy is active
            if self._is_active and indicators['indicators_ready']:
                signal = self._generate_signal(
                    current_price=float(market_data.close),
                    current_volume=market_data.volume,
                    current_time=market_data.timestamp.time()
                )

                result['signal'] = signal

                # Update signal statistics
                self._update_signal_stats(signal)

            else:
                result['signal'] = {
                    'signal_type': SignalType.NO_SIGNAL,
                    'reasoning': self._get_inactive_reasons()
                }

        except Exception as e:
            result['error'] = str(e)
            result['signal'] = {
                'signal_type': SignalType.NO_SIGNAL,
                'reasoning': [f"Error processing data: {e}"]
            }

        return result

    def _generate_signal(
        self,
        current_price: float,
        current_volume: int,
        current_time: time
    ) -> Dict:
        """Generate trading signal based on current conditions."""
        # Check if we have an open position
        position_open = self._current_position is not None

        if position_open:
            # Generate exit signal for open position
            return self.signal_generator.generate_exit_signal(
                current_price=current_price,
                entry_price=self._current_position['entry_price'],
                vwap_price=self._current_position.get('current_vwap', current_price),
                current_time=current_time,
                stop_loss_price=self._current_position['stop_loss_price'],
                target_price=self._current_position.get('target_price')
            )
        else:
            # Generate entry signal
            return self.signal_generator.generate_entry_signal(
                indicator_manager=self.indicator_manager,
                current_price=current_price,
                current_volume=current_volume,
                current_time=current_time,
                position_open=False
            )

    def _update_signal_stats(self, signal: Dict) -> None:
        """Update signal generation statistics."""
        signal_type = signal.get('signal_type', SignalType.NO_SIGNAL)

        if signal_type != SignalType.NO_SIGNAL:
            self._daily_stats['signals_generated'] += 1
            self._daily_stats['last_signal_time'] = datetime.now()

        # Update signal type counters
        if hasattr(signal_type, 'value'):
            signal_type_str = signal_type.value
        else:
            signal_type_str = str(signal_type)

        if signal_type_str in self._daily_stats['signals_by_type']:
            self._daily_stats['signals_by_type'][signal_type_str] += 1

    def _get_inactive_reasons(self) -> List[str]:
        """Get reasons why strategy is inactive."""
        reasons = []

        if not self._is_active:
            reasons.append("Strategy not activated")

        if not self.trading_config.strategy_enabled:
            reasons.append("Strategy execution disabled in configuration")

        if not self._daily_stats['indicators_ready']:
            reasons.append("Indicators not ready (insufficient data)")

        return reasons

    def _get_position_status(self) -> Dict:
        """Get current position status."""
        if self._current_position is None:
            return {
                'has_position': False,
                'position': None
            }

        return {
            'has_position': True,
            'position': self._current_position.copy()
        }

    def activate_strategy(self) -> Dict:
        """
        Activate strategy for trading.

        Returns:
            Dict: Activation result
        """
        if self._is_active:
            return {
                'success': False,
                'message': 'Strategy already active'
            }

        # Validate configuration
        risk_validation = self.risk_config.validate_configuration_safety()
        if not risk_validation['safe']:
            return {
                'success': False,
                'message': 'Risk configuration validation failed',
                'errors': risk_validation['errors']
            }

        # Validate indicators readiness
        if not self.indicator_manager.is_ready_for_signals():
            return {
                'success': False,
                'message': 'Strategy not ready - indicators not ready (insufficient data)'
            }

        self._is_active = True
        self._daily_stats['strategy_start_time'] = datetime.now()

        return {
            'success': True,
            'message': 'Strategy activated successfully',
            'activated_at': self._daily_stats['strategy_start_time']
        }

    def deactivate_strategy(self, reason: str = "Manual deactivation") -> Dict:
        """
        Deactivate strategy.

        Args:
            reason: Reason for deactivation

        Returns:
            Dict: Deactivation result
        """
        was_active = self._is_active
        self._is_active = False

        return {
            'success': True,
            'message': f'Strategy deactivated: {reason}',
            'was_active': was_active,
            'deactivated_at': datetime.now()
        }

    def open_position(
        self,
        entry_price: float,
        quantity: int,
        stop_loss_price: float,
        target_price: Optional[float] = None,
        signal_context: Optional[Dict] = None
    ) -> Dict:
        """
        Open new position (called by execution engine).

        Args:
            entry_price: Position entry price
            quantity: Position quantity
            stop_loss_price: Stop loss price
            target_price: Target price (optional)
            signal_context: Context from signal generation

        Returns:
            Dict: Position opening result
        """
        if self._current_position is not None:
            return {
                'success': False,
                'message': 'Position already open - MVP allows only one position'
            }

        # Calculate position value for risk validation
        position_value = Decimal(str(entry_price)) * quantity
        max_loss = Decimal(str(entry_price - stop_loss_price)) * quantity

        # Validate position size
        capital = Decimal('100000.00')  # This should come from risk manager
        is_valid, reason = self.risk_config.validate_trade_risk(
            capital=capital,
            position_value=position_value,
            max_loss_amount=max_loss,
            trades_taken_today=self._daily_stats['trades_count']
        )

        if not is_valid:
            return {
                'success': False,
                'message': f'Risk validation failed: {reason}'
            }

        # Open position
        self._current_position = {
            'entry_price': entry_price,
            'quantity': quantity,
            'stop_loss_price': stop_loss_price,
            'target_price': target_price,
            'entry_time': datetime.now(),
            'signal_context': signal_context or {},
            'current_vwap': self.indicator_manager.get_current_indicators()['vwap']['current_value']
        }

        self._daily_stats['trades_count'] += 1

        return {
            'success': True,
            'message': 'Position opened successfully',
            'position': self._current_position.copy()
        }

    def close_position(self, exit_price: float, exit_reason: str) -> Dict:
        """
        Close current position (called by execution engine).

        Args:
            exit_price: Position exit price
            exit_reason: Reason for exit

        Returns:
            Dict: Position closing result
        """
        if self._current_position is None:
            return {
                'success': False,
                'message': 'No position to close'
            }

        # Calculate PnL
        entry_price = self._current_position['entry_price']
        quantity = self._current_position['quantity']

        gross_pnl = (exit_price - entry_price) * quantity
        pnl_percentage = (gross_pnl / (entry_price * quantity)) * 100

        # Calculate costs (simplified)
        total_costs = self.trading_config.calculate_total_costs(
            entry_value=Decimal(str(entry_price * quantity)),
            exit_value=Decimal(str(exit_price * quantity))
        )

        net_pnl = gross_pnl - float(total_costs)

        closed_position = {
            **self._current_position,
            'exit_price': exit_price,
            'exit_time': datetime.now(),
            'exit_reason': exit_reason,
            'gross_pnl': gross_pnl,
            'total_costs': float(total_costs),
            'net_pnl': net_pnl,
            'pnl_percentage': pnl_percentage,
            'hold_duration_minutes': (
                datetime.now() - self._current_position['entry_time']
            ).total_seconds() / 60
        }

        self._current_position = None

        return {
            'success': True,
            'message': 'Position closed successfully',
            'closed_position': closed_position
        }

    def get_strategy_status(self) -> Dict:
        """
        Get comprehensive strategy status.

        Returns:
            Dict: Complete strategy status
        """
        return {
            'strategy_name': self._strategy_name,
            'is_active': self._is_active,
            'indicators_status': self.indicator_manager.get_current_indicators(),
            'position_status': self._get_position_status(),
            'daily_stats': self._daily_stats.copy(),
            'configuration': {
                'volume_sma_period': self.indicator_manager.volume_sma_period,
                'vwap_threshold': self.trading_config.vwap_deviation_threshold,
                'volume_threshold': self.trading_config.volume_multiplier_threshold,
                'risk_per_trade': self.risk_config.risk_per_trade_percentage,
                'max_daily_loss': self.risk_config.max_daily_loss_percentage
            }
        }

    def reset_for_new_day(self) -> None:
        """Reset strategy state for new trading day."""
        # Reset indicators
        self.indicator_manager.reset_for_new_day()

        # Reset daily statistics
        self._daily_stats = self._init_daily_stats()

        # Strategy remains active/inactive as set
        # Positions should be square-off before market close

    def analyze_historical_data(
        self,
        market_data_list: List[MarketData]
    ) -> Dict:
        """
        Analyze historical data with strategy.

        Args:
            market_data_list: List of historical market data

        Returns:
            Dict: Historical analysis results
        """
        if not market_data_list:
            return {
                'error': 'No market data provided'
            }

        # Calculate indicators for all data
        indicators_df = self.indicator_manager.calculate_indicators_from_data(market_data_list)

        # Generate signals for all data points
        signals_df = self.indicator_manager.generate_entry_signals(indicators_df)

        # Analyze signal quality
        total_signals = len(signals_df[signals_df['entry_signal'] == True])
        strong_signals = len(signals_df[signals_df['signal_strength'] == 'STRONG'])
        moderate_signals = len(signals_df[signals_df['signal_strength'] == 'MODERATE'])

        return {
            'total_data_points': len(market_data_list),
            'indicators_calculated': len(indicators_df),
            'entry_signals_generated': total_signals,
            'signal_quality': {
                'strong': strong_signals,
                'moderate': moderate_signals,
                'total': total_signals
            },
            'indicators_summary': {
                'vwap_range': {
                    'min': float(indicators_df['vwap'].min()) if 'vwap' in indicators_df.columns else None,
                    'max': float(indicators_df['vwap'].max()) if 'vwap' in indicators_df.columns else None,
                },
                'volume_analysis': {
                    'avg_volume': float(indicators_df['volume'].mean()) if 'volume' in indicators_df.columns else None,
                    'avg_volume_sma': float(indicators_df['volume_sma'].mean()) if 'volume_sma' in indicators_df.columns else None
                }
            }
        }