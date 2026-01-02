"""
Core Risk Manager - The Guardian of Capital Protection.

This is the MOST CRITICAL component of the trading system. Every trade
MUST pass through this manager for validation. No exceptions.

Responsibilities:
- Position sizing validation (max 0.5% risk per trade)
- Daily loss tracking and enforcement (max 1% daily loss)
- Trade count limits (max 3 trades per day)
- Kill switch activation on violations
- Comprehensive audit trail
- Real-time risk monitoring

CRITICAL: This class has the authority to halt all trading operations.
"""

import logging
from datetime import date, datetime
from decimal import Decimal
from typing import Dict, Optional, Tuple

from sqlalchemy.orm import Session

from ..config.risk_config import RiskConfig
from ..database import db_manager
from ..models.risk_management import (
    DailyRiskSummary,
    RiskEvent,
    RiskEventType,
    RiskEventSeverity
)

logger = logging.getLogger(__name__)


class RiskManager:
    """
    Core Risk Management Engine.

    This class enforces ALL risk rules and has the authority to:
    - Approve or reject trades
    - Calculate position sizes
    - Halt trading operations
    - Track daily losses in real-time
    - Generate risk alerts and events

    CRITICAL: No trade can bypass this manager's validation.
    """

    def __init__(self, risk_config: Optional[RiskConfig] = None):
        """
        Initialize the Risk Manager.

        Args:
            risk_config: Risk configuration (defaults to global config)
        """
        self.risk_config = risk_config or RiskConfig()
        self._validate_configuration()

        # Risk state
        self._is_active = False
        self._kill_switch_active = False
        self._daily_summary: Optional[DailyRiskSummary] = None
        self._starting_capital = Decimal('100000.00')  # TODO: Get from portfolio manager

        logger.info("RiskManager initialized with strict capital protection")

    def _validate_configuration(self) -> None:
        """Validate that risk configuration is safe."""
        validation = self.risk_config.validate_configuration_safety()

        if not validation['safe']:
            error_msg = f"CRITICAL: Unsafe risk configuration detected: {validation['errors']}"
            logger.critical(error_msg)
            raise ValueError(error_msg)

        if validation['warnings']:
            logger.warning(f"Risk configuration warnings: {validation['warnings']}")

    def start_trading_day(self, starting_capital: Decimal, trading_date: Optional[date] = None) -> Dict:
        """
        Initialize risk manager for a new trading day.

        Args:
            starting_capital: Capital available for trading
            trading_date: Date for the trading day (defaults to today)

        Returns:
            Dict: Initialization result
        """
        try:
            # Initialize database if needed
            if not db_manager.engine:
                db_manager.initialize()
                db_manager.create_tables()

            with db_manager.get_session() as session:
                today = trading_date or date.today()

                # Check if daily summary already exists
                existing_summary = session.query(DailyRiskSummary).filter_by(
                    trading_date=today
                ).first()

                if existing_summary:
                    self._daily_summary = existing_summary
                    self._daily_summary.trading_enabled = True  # Ensure trading is enabled
                    logger.info(f"Resuming trading day with existing risk summary (trading enabled): {existing_summary}")
                else:
                    # Create new daily summary
                    self._daily_summary = DailyRiskSummary(
                        trading_date=today,
                        capital_at_start=starting_capital,
                        current_capital=starting_capital,
                        daily_loss_limit=starting_capital * Decimal(str(self.risk_config.max_daily_loss_percentage)),
                        max_position_size=starting_capital * Decimal(str(self.risk_config.risk_per_trade_percentage)),
                        max_trades_allowed=self.risk_config.max_trades_per_day,

                        realized_pnl=Decimal("0"),
                        unrealized_pnl=Decimal("0"),
                        total_pnl=Decimal("0"),
                        trading_enabled=True,
                        daily_limit_breached=False,
                        last_updated=datetime.now()
                    )
                    session.add(self._daily_summary)
                    session.commit()
                    logger.info(f"Created new daily risk summary: {self._daily_summary}")

                # Log startup event
                startup_event = RiskEvent(
                    event_type=RiskEventType.RISK_MANAGER_STARTED.value,
                    severity=RiskEventSeverity.INFO.value,
                    message=f"Risk Manager started for trading day {today}",
                    context_data={
                        'starting_capital': float(starting_capital),
                        'daily_loss_limit': float(self._daily_summary.daily_loss_limit),
                        'max_position_size': float(self._daily_summary.max_position_size),
                        'max_trades_allowed': self._daily_summary.max_trades_allowed
                    },
                    trading_date=today
                )
                session.add(startup_event)
                session.commit()

                self._starting_capital = starting_capital
                self._is_active = True
                self._kill_switch_active = False

                return {
                    'success': True,
                    'message': 'Risk Manager activated for trading day',
                    'daily_summary': {
                        'trading_date': str(today),
                        'starting_capital': float(starting_capital),
                        'daily_loss_limit': float(self._daily_summary.daily_loss_limit),
                        'max_position_size': float(self._daily_summary.max_position_size),
                        'trades_remaining': self._daily_summary.remaining_trades,
                        'trading_enabled': self._daily_summary.trading_enabled
                    }
                }

        except Exception as e:
            logger.critical(f"Failed to start trading day: {e}")
            return {
                'success': False,
                'message': f'Risk Manager startup failed: {e}'
            }

    def validate_new_trade(
        self,
        entry_price: Decimal,
        quantity: int,
        stop_loss_price: Decimal,
        symbol: str,
        side: str = "LONG"
    ) -> Tuple[bool, str, Optional[Dict]]:
        """
        Validate if a new trade can be executed.

        This is the CRITICAL validation gate. No trade can proceed without
        this method returning True.

        Args:
            entry_price: Planned entry price
            quantity: Number of shares
            stop_loss_price: Stop loss price
            symbol: Trading symbol

        Returns:
            Tuple[bool, str, Optional[Dict]]: (approved, reason, risk_data)
        """
        if self._kill_switch_active:
            return False, "KILL SWITCH ACTIVE - All trading halted", None

        if not self._is_active:
            return False, "Risk Manager not active", None

        if not self._daily_summary:
            return False, "Daily risk summary not initialized", None

        try:
            # Calculate trade value
            position_value = entry_price * quantity

            # Calculate trade risk based on side
            if side == "LONG":
                max_loss = (entry_price - stop_loss_price) * quantity
                if stop_loss_price >= entry_price:
                    return False, "Stop loss must be below entry price for long positions", None
            else:  # SHORT
                max_loss = (stop_loss_price - entry_price) * quantity
                if stop_loss_price <= entry_price:
                    return False, "Stop loss must be above entry price for short positions", None

            # Validate trade parameters
            if entry_price <= 0 or quantity <= 0 or stop_loss_price <= 0:
                return False, "Invalid trade parameters (negative or zero values)", None

            # Use the daily summary's comprehensive validation
            can_trade, reason = self._daily_summary.can_take_new_position(max_loss)

            if not can_trade:
                # Log rejection event
                self._log_risk_event(
                    RiskEventType.POSITION_SIZE_VIOLATION,
                    f"Trade rejected: {reason}",
                    RiskEventSeverity.WARNING,
                    context={
                        'symbol': symbol,
                        'entry_price': float(entry_price),
                        'quantity': quantity,
                        'position_value': float(position_value),
                        'max_loss': float(max_loss),
                        'rejection_reason': reason
                    }
                )
                return False, reason, None

            # Calculate risk metrics for approved trade
            risk_data = {
                'position_value': float(position_value),
                'max_loss': float(max_loss),
                'risk_percentage': float(max_loss / self._daily_summary.capital_at_start * 100),
                'trades_remaining_after': self._daily_summary.remaining_trades - 1,
                'capital_at_risk': float(max_loss),
                'loss_buffer_remaining': float(self._daily_summary.loss_buffer_remaining - max_loss)
            }

            logger.info(f"Trade validation APPROVED: {symbol} - Risk: {risk_data['risk_percentage']:.3f}%")

            return True, "Trade approved by Risk Manager", risk_data

        except Exception as e:
            logger.error(f"Error validating trade: {e}")
            return False, f"Risk validation error: {e}", None

    def calculate_optimal_position_size(
        self,
        entry_price: Decimal,
        stop_loss_price: Decimal,
        available_capital: Optional[Decimal] = None,
        side: str = "LONG"
    ) -> Tuple[int, Decimal, Dict]:
        """
        Calculate the optimal position size based on risk parameters.

        Args:
            entry_price: Planned entry price
            stop_loss_price: Stop loss price
            available_capital: Available capital (uses current if None)

        Returns:
            Tuple[int, Decimal, Dict]: (quantity, risk_amount, calculation_details)
        """
        if not self._daily_summary:
            raise RuntimeError("Risk Manager not initialized for trading day")

        capital = available_capital or self._daily_summary.current_capital

        try:
            quantity, risk_amount = self.risk_config.calculate_position_size(
                capital=capital,
                entry_price=entry_price,
                stop_loss_price=stop_loss_price,
                side=side
            )

            # Additional validation against daily limits
            max_allowed_risk = self._daily_summary.max_position_size
            if risk_amount > max_allowed_risk:
                # Adjust quantity to fit within limits
                if side == "LONG":
                    risk_per_share = entry_price - stop_loss_price
                else:
                    risk_per_share = stop_loss_price - entry_price
                
                quantity = int(max_allowed_risk / risk_per_share)
                risk_amount = Decimal(quantity) * risk_per_share

            calculation_details = {
                'method': 'fixed_risk',
                'side': side,
                'risk_per_share': float(entry_price - stop_loss_price if side == "LONG" else stop_loss_price - entry_price),
                'max_risk_amount': float(max_allowed_risk),
                'calculated_quantity': quantity,
                'actual_risk_amount': float(risk_amount),
                'risk_percentage': float(risk_amount / capital * 100),
                'capital_used': float(capital)
            }

            return quantity, risk_amount, calculation_details

        except Exception as e:
            logger.error(f"Error calculating position size: {e}")
            raise

    def register_trade_execution(self, trade_data: Dict, trading_date: Optional[date] = None) -> Dict:
        """
        Register that a trade has been executed.

        Args:
            trade_data: Trade execution details
            trading_date: Date for the trade (defaults to today)

        Returns:
            Dict: Registration result
        """
        if not self._daily_summary:
            return {'success': False, 'message': 'Risk Manager not initialized'}

        try:
            # Initialize database if needed
            if not db_manager.engine:
                db_manager.initialize()
                db_manager.create_tables()

            with db_manager.get_session() as session:
                current_date = trading_date or date.today()
                # Increment trade count
                trade_within_limits = self._daily_summary.increment_trade_count()

                # Log trade execution
                execution_event = RiskEvent(
                    event_type="TRADE_EXECUTED",
                    severity=RiskEventSeverity.INFO.value,
                    message=f"Trade executed: {trade_data.get('symbol', 'UNKNOWN')}",
                    context_data=trade_data,
                    trading_date=current_date
                )
                session.add(execution_event)

                # Update database
                session.merge(self._daily_summary)
                session.commit()

                # Check if trade limits exceeded
                if not trade_within_limits:
                    self._activate_kill_switch("Maximum daily trades exceeded", session)
                    return {
                        'success': False,
                        'message': 'Trade executed but daily limit exceeded - trading halted'
                    }

                return {
                    'success': True,
                    'message': 'Trade execution registered',
                    'trades_remaining': self._daily_summary.remaining_trades
                }

        except Exception as e:
            logger.error(f"Error registering trade execution: {e}")
            return {'success': False, 'message': f'Registration error: {e}'}

    def update_pnl(self, realized_pnl_change: Decimal, unrealized_pnl_total: Decimal, trading_date: Optional[date] = None) -> Dict:
        """
        Update profit/loss and check for daily loss limits.

        Args:
            realized_pnl_change: Change in realized P&L
            unrealized_pnl_total: Current total unrealized P&L
            trading_date: Date for the update (defaults to today)

        Returns:
            Dict: Update result with any risk violations
        """
        if not self._daily_summary:
            return {'success': False, 'message': 'Risk Manager not initialized'}

        try:
            current_date = trading_date or date.today()
            # Initialize database if needed
            if not db_manager.engine:
                db_manager.initialize()
                db_manager.create_tables()

            with db_manager.get_session() as session:
                # Store previous values for comparison
                previous_total_pnl = self._daily_summary.total_pnl
                was_at_limit = self._daily_summary.is_at_daily_limit

                # Update PnL (this method handles limit checking)
                self._daily_summary.update_pnl(realized_pnl_change, unrealized_pnl_total)

                # Check if daily limit was breached
                if self._daily_summary.daily_limit_breached:
                    # Daily loss limit breached for first time
                    self._activate_kill_switch("Daily loss limit breached", session, trading_date=current_date)

                    breach_event = RiskEvent.create_critical(
                        RiskEventType.DAILY_LIMIT_BREACH,
                        f"CRITICAL: Daily loss limit breached. Total PnL: {self._daily_summary.total_pnl}",
                        context={
                            'previous_pnl': float(previous_total_pnl),
                            'current_pnl': float(self._daily_summary.total_pnl),
                            'daily_limit': float(self._daily_summary.daily_loss_limit),
                            'realized_pnl': float(self._daily_summary.realized_pnl),
                            'unrealized_pnl': float(self._daily_summary.unrealized_pnl)
                        }
                    )
                    breach_event.trading_date = current_date
                    session.add(breach_event)

                # Check for warning thresholds (80% of daily limit)
                elif not was_at_limit and self._daily_summary.total_pnl <= -self._daily_summary.daily_loss_limit * Decimal('0.8'):
                    warning_event = RiskEvent.create_warning(
                        "WARNING: Approaching daily loss limit (80% reached)",
                        context={
                            'current_pnl': float(self._daily_summary.total_pnl),
                            'daily_limit': float(self._daily_summary.daily_loss_limit),
                            'percentage_of_limit': float(abs(self._daily_summary.total_pnl) / self._daily_summary.daily_loss_limit * 100)
                        }
                    )
                    session.add(warning_event)

                # Update database
                session.merge(self._daily_summary)
                session.commit()

                return {
                    'success': True,
                    'daily_limit_breached': self._daily_summary.daily_limit_breached,
                    'trading_halted': not self._daily_summary.trading_enabled,
                    'current_pnl': float(self._daily_summary.total_pnl),
                    'daily_loss_percentage': self._daily_summary.daily_loss_pct,
                    'loss_buffer_remaining': float(self._daily_summary.loss_buffer_remaining)
                }

        except Exception as e:
            logger.error(f"Error updating PnL: {e}")
            return {'success': False, 'message': f'PnL update error: {e}'}

    def _activate_kill_switch(self, reason: str, session: Session, trading_date: Optional[date] = None) -> None:
        """
        Activate emergency kill switch to halt all trading.

        Args:
            reason: Reason for activation
            session: Database session
            trading_date: Date for the event
        """
        self._kill_switch_active = True
        self._is_active = False
        current_date = trading_date or date.today()

        logger.critical(f"KILL SWITCH ACTIVATED: {reason}")

        # Log critical event
        kill_switch_event = RiskEvent.create_critical(
            RiskEventType.SYSTEM_HALT_TRIGGERED,
            f"EMERGENCY: Kill switch activated - {reason}",
            context={
                'reason': reason,
                'time_activated': datetime.now().isoformat(),
                'daily_summary_id': self._daily_summary.id if self._daily_summary else None
            }
        )
        kill_switch_event.trading_date = current_date
        session.add(kill_switch_event)

    def _log_risk_event(
        self,
        event_type: RiskEventType,
        message: str,
        severity: RiskEventSeverity,
        context: Optional[Dict] = None,
        trading_date: Optional[date] = None
    ) -> None:
        """Log a risk management event."""
        try:
            current_date = trading_date or date.today()
            # Initialize database if needed
            if not db_manager.engine:
                db_manager.initialize()
                db_manager.create_tables()

            with db_manager.get_session() as session:
                event = RiskEvent(
                    event_type=event_type.value,
                    severity=severity.value,
                    message=message,
                    context_data=context,
                    trading_date=current_date
                )
                session.add(event)
                session.commit()
        except Exception as e:
            logger.error(f"Failed to log risk event: {e}")

    def get_risk_status(self) -> Dict:
        """
        Get comprehensive risk status.

        Returns:
            Dict: Complete risk status
        """
        if not self._daily_summary:
            return {
                'status': 'inactive',
                'message': 'Risk Manager not initialized'
            }

        return {
            'status': 'active' if self._is_active else 'inactive',
            'kill_switch_active': self._kill_switch_active,
            'trading_enabled': self._daily_summary.trading_enabled,
            'daily_summary': {
                'trading_date': str(self._daily_summary.trading_date),
                'trades_taken': self._daily_summary.trades_taken,
                'trades_remaining': self._daily_summary.remaining_trades,
                'realized_pnl': float(self._daily_summary.realized_pnl),
                'unrealized_pnl': float(self._daily_summary.unrealized_pnl),
                'total_pnl': float(self._daily_summary.total_pnl),
                'daily_loss_percentage': self._daily_summary.daily_loss_pct,
                'daily_limit_breached': self._daily_summary.daily_limit_breached,
                'loss_buffer_remaining': float(self._daily_summary.loss_buffer_remaining)
            },
            'limits': {
                'max_trades_per_day': self._daily_summary.max_trades_allowed,
                'daily_loss_limit': float(self._daily_summary.daily_loss_limit),
                'max_position_size': float(self._daily_summary.max_position_size),
                'risk_per_trade_percentage': self.risk_config.risk_per_trade_percentage * 100
            }
        }

    def force_stop_trading(self, reason: str = "Manual stop") -> Dict:
        """
        Manually stop all trading operations.

        Args:
            reason: Reason for stopping

        Returns:
            Dict: Stop result
        """
        try:
            # Initialize database if needed
            if not db_manager.engine:
                db_manager.initialize()
                db_manager.create_tables()

            with db_manager.get_session() as session:
                self._activate_kill_switch(f"Manual stop: {reason}", session)

                if self._daily_summary:
                    self._daily_summary.trading_enabled = False
                    self._daily_summary.algo_disabled = True
                    self._daily_summary.risk_violation_reason = reason
                    session.merge(self._daily_summary)

                session.commit()

                return {
                    'success': True,
                    'message': f'Trading halted: {reason}',
                    'kill_switch_active': True
                }

        except Exception as e:
            logger.error(f"Error stopping trading: {e}")
            return {
                'success': False,
                'message': f'Failed to stop trading: {e}'
            }

    def end_trading_day(self, trading_date: Optional[date] = None) -> Dict:
        """
        End the trading day and finalize risk summary.

        Args:
            trading_date: Date for the end of day (defaults to today)

        Returns:
            Dict: End of day result
        """
        try:
            current_date = trading_date or date.today()
            # Initialize database if needed
            if not db_manager.engine:
                db_manager.initialize()
                db_manager.create_tables()

            with db_manager.get_session() as session:
                # Log end of day
                end_event = RiskEvent(
                    event_type=RiskEventType.RISK_MANAGER_STOPPED.value,
                    severity=RiskEventSeverity.INFO.value,
                    message="Risk Manager stopped - End of trading day",
                    context_data={
                        'final_pnl': float(self._daily_summary.total_pnl) if self._daily_summary else 0,
                        'trades_taken': self._daily_summary.trades_taken if self._daily_summary else 0,
                        'trading_date': str(current_date)
                    },
                    trading_date=current_date
                )
                session.add(end_event)
                session.commit()

                self._is_active = False

                return {
                    'success': True,
                    'message': 'Trading day ended',
                    'final_summary': self.get_risk_status() if self._daily_summary else None
                }

        except Exception as e:
            logger.error(f"Error ending trading day: {e}")
            return {
                'success': False,
                'message': f'Failed to end trading day: {e}'
            }

    @property
    def is_active(self) -> bool:
        """Check if Risk Manager is active."""
        return self._is_active and not self._kill_switch_active

    @property
    def kill_switch_active(self) -> bool:
        """Check if kill switch is active."""
        return self._kill_switch_active

    def get_daily_summary(self) -> Dict:
        """
        Get summary for current trading day.

        Returns:
            Dict: Daily summary statistics
        """
        if not self._daily_summary:
            return {
                'trading_date': str(date.today()),
                'starting_capital': float(self._starting_capital),
                'ending_capital': float(self._starting_capital),
                'daily_pnl': 0.0,
                'trades_taken': 0,
                'realized_pnl': 0.0,
                'unrealized_pnl': 0.0,
                'total_pnl': 0.0,
                'trading_enabled': False,
                'daily_loss_percentage': 0.0,
                'remaining_trades': 0,
                'max_position_size': 0.0,
                'daily_loss_limit': 0.0
            }

        return {
            'trading_date': str(self._daily_summary.trading_date),
            'starting_capital': float(self._daily_summary.capital_at_start),
            'ending_capital': float(self._daily_summary.current_capital),
            'daily_pnl': float(self._daily_summary.total_pnl),
            'trades_taken': self._daily_summary.trades_taken,
            'realized_pnl': float(self._daily_summary.realized_pnl),
            'unrealized_pnl': float(self._daily_summary.unrealized_pnl),
            'total_pnl': float(self._daily_summary.total_pnl),
            'trading_enabled': self._daily_summary.trading_enabled,
            'daily_loss_percentage': self._daily_summary.daily_loss_pct,
            'remaining_trades': self._daily_summary.remaining_trades,
            'max_position_size': float(self._daily_summary.max_position_size),
            'daily_loss_limit': float(self._daily_summary.daily_loss_limit)
        }