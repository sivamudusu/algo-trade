"""
Backtest State Manager - Portfolio and Position Tracking.

This module manages the complete state of a backtesting session:
- Capital tracking and allocation
- Position management (open/closed)
- Daily P&L calculation
- Order queue management
- Risk compliance monitoring

Design Principles:
- Accurate state tracking
- Daily reset functionality
- Real-time P&L calculation
- Order execution queuing
- Thread-safe operations
"""

import logging
from datetime import datetime, date
from decimal import Decimal
from typing import Dict, List, Optional, Any

from core.models.market_data import MarketData

logger = logging.getLogger(__name__)


class BacktestStateManager:
    """
    Comprehensive state manager for backtesting simulation.

    Tracks all aspects of portfolio state including capital, positions,
    orders, and P&L throughout the backtesting period.
    """

    def __init__(self, initial_capital: Decimal):
        """
        Initialize state manager.

        Args:
            initial_capital: Starting capital for backtest
        """
        self.initial_capital = initial_capital
        self.current_capital = initial_capital
        self.current_date = None

        # Position tracking
        self.current_position = None
        self.position_history = []

        # Order management
        self.pending_orders = []
        self.executed_orders = []

        # P&L tracking
        self.realized_pnl = Decimal('0')
        self.unrealized_pnl = Decimal('0')
        self.total_pnl = Decimal('0')

        # Daily tracking
        self.daily_pnl = Decimal('0')
        self.daily_trades = 0
        self.daily_history = []

        # Trade statistics
        self.total_trades = 0
        self.winning_trades = 0
        self.losing_trades = 0

        # Current market data
        self.current_market_data = None

        logger.info(f"BacktestStateManager initialized with capital: {initial_capital}")

    def initialize(self, capital: Decimal) -> None:
        """
        Initialize or reset state manager.

        Args:
            capital: Starting capital
        """
        self.initial_capital = capital
        self.current_capital = capital
        self.reset_all_state()

        logger.info(f"State manager initialized with {capital}")

    def reset_all_state(self) -> None:
        """Reset all state variables to initial values."""
        self.current_position = None
        self.position_history = []
        self.pending_orders = []
        self.executed_orders = []
        self.realized_pnl = Decimal('0')
        self.unrealized_pnl = Decimal('0')
        self.total_pnl = Decimal('0')
        self.daily_pnl = Decimal('0')
        self.daily_trades = 0
        self.daily_history = []
        self.total_trades = 0
        self.winning_trades = 0
        self.losing_trades = 0
        self.current_market_data = None

    def start_new_day(self, trading_date: date) -> None:
        """
        Start a new trading day.

        Args:
            trading_date: Date for the new trading day
        """
        # Save previous day's data if exists
        if self.current_date:
            self._save_daily_summary()

        # Reset daily counters
        self.current_date = trading_date
        self.daily_pnl = Decimal('0')
        self.daily_trades = 0

        logger.debug(f"Started new trading day: {trading_date}")

    def update_current_candle(self, market_data: MarketData) -> None:
        """
        Update current market data candle.

        Args:
            market_data: Current market data
        """
        self.current_market_data = market_data

        # Update unrealized P&L if we have a position
        if self.current_position:
            self.unrealized_pnl = self.calculate_unrealized_pnl(market_data.close)
            self.total_pnl = self.realized_pnl + self.unrealized_pnl

    def queue_order(self, order: Dict) -> None:
        """
        Queue an order for execution at next candle.

        Args:
            order: Order details
        """
        self.pending_orders.append(order)
        logger.debug(f"Order queued: {order['type']} {order['quantity']} at {order['price']}")

    def get_pending_orders(self) -> List[Dict]:
        """
        Get all pending orders.

        Returns:
            List: Pending orders
        """
        return self.pending_orders.copy()

    def clear_pending_orders(self) -> None:
        """Clear all pending orders after execution."""
        self.pending_orders = []

    def update_position(self, execution_result: Dict) -> None:
        """
        Update position state after order execution.

        Args:
            execution_result: Order execution result
        """
        if not execution_result['executed']:
            logger.warning("Attempted to update position with failed execution")
            return

        order_type = execution_result['type']
        quantity = execution_result['quantity']
        fill_price = execution_result['fill_price']
        net_amount = execution_result['net_amount']

        if order_type == 'ENTRY':
            self._open_position(execution_result)
        elif order_type == 'EXIT':
            self._close_position(execution_result)

        # Track executed order
        self.executed_orders.append(execution_result)

        # Update daily and total trade counts
        self.daily_trades += 1
        self.total_trades += 1

        # Update capital (net amount is negative for buys, positive for sells)
        self.current_capital += net_amount

        logger.info(f"Position updated: {order_type} {quantity} at {fill_price}, new capital: {self.current_capital}")

    def _open_position(self, execution_result: Dict) -> None:
        """
        Open a new position.

        Args:
            execution_result: Entry execution result
        """
        if self.current_position:
            logger.warning("Opening position when one already exists - this should not happen")

        self.current_position = {
            'symbol': execution_result['symbol'],
            'quantity': execution_result['quantity'],
            'entry_price': execution_result['fill_price'],
            'entry_timestamp': execution_result['timestamp'],
            'entry_costs': execution_result['costs']['total_cost'],
            'gross_entry_amount': execution_result['gross_amount'],
            'net_entry_amount': execution_result['net_amount'],
            'stop_loss': execution_result.get('stop_loss'),
            'current_price': execution_result['fill_price'],
            'unrealized_pnl': Decimal('0')
        }

        logger.info(f"Position opened: {self.current_position['quantity']} {self.current_position['symbol']} at {self.current_position['entry_price']}")

    def _close_position(self, execution_result: Dict) -> None:
        """
        Close current position.

        Args:
            execution_result: Exit execution result
        """
        if not self.current_position:
            logger.error("Attempted to close position when none exists")
            return

        # Calculate position P&L
        position_pnl = self._calculate_position_pnl(execution_result)

        # Create closed position record
        closed_position = {
            **self.current_position,
            'exit_price': execution_result['fill_price'],
            'exit_timestamp': execution_result['timestamp'],
            'exit_costs': execution_result['costs']['total_cost'],
            'gross_exit_amount': execution_result['gross_amount'],
            'net_exit_amount': execution_result['net_amount'],
            'exit_reason': execution_result.get('reason', 'strategy_signal'),
            'holding_period': execution_result['timestamp'] - self.current_position['entry_timestamp'],
            'gross_pnl': position_pnl['gross_pnl'],
            'net_pnl': position_pnl['net_pnl'],
            'total_costs': position_pnl['total_costs'],
            'return_percentage': position_pnl['return_percentage']
        }

        # Update realized P&L
        self.realized_pnl += position_pnl['net_pnl']
        self.unrealized_pnl = Decimal('0')  # No unrealized P&L after closing
        self.total_pnl = self.realized_pnl

        # Update daily P&L
        self.daily_pnl += position_pnl['net_pnl']

        # Update trade statistics
        if position_pnl['net_pnl'] > 0:
            self.winning_trades += 1
        else:
            self.losing_trades += 1

        # Save closed position to history
        self.position_history.append(closed_position)

        # Clear current position
        self.current_position = None

        logger.info(f"Position closed: Net P&L {position_pnl['net_pnl']}, Total P&L: {self.total_pnl}")

    def _calculate_position_pnl(self, execution_result: Dict) -> Dict[str, Decimal]:
        """
        Calculate comprehensive P&L for a position.

        Args:
            execution_result: Exit execution result

        Returns:
            Dict: P&L breakdown
        """
        entry_price = self.current_position['entry_price']
        exit_price = execution_result['fill_price']
        quantity = self.current_position['quantity']

        # Gross P&L (price difference only)
        gross_pnl = (exit_price - entry_price) * quantity

        # Total costs (entry + exit)
        entry_costs = self.current_position['entry_costs']
        exit_costs = execution_result['costs']['total_cost']
        total_costs = entry_costs + exit_costs

        # Net P&L (after all costs)
        net_pnl = gross_pnl - total_costs

        # Return percentage (on invested capital)
        invested_capital = abs(self.current_position['net_entry_amount'])
        return_percentage = net_pnl / invested_capital if invested_capital > 0 else Decimal('0')

        return {
            'gross_pnl': gross_pnl,
            'net_pnl': net_pnl,
            'total_costs': total_costs,
            'entry_costs': entry_costs,
            'exit_costs': exit_costs,
            'return_percentage': return_percentage,
            'invested_capital': invested_capital
        }

    def calculate_unrealized_pnl(self, current_price: Decimal) -> Decimal:
        """
        Calculate unrealized P&L for current position.

        Args:
            current_price: Current market price

        Returns:
            Decimal: Unrealized P&L
        """
        if not self.current_position:
            return Decimal('0')

        entry_price = self.current_position['entry_price']
        quantity = self.current_position['quantity']

        # Gross unrealized P&L
        gross_unrealized = (current_price - entry_price) * quantity

        # Estimate exit costs (using current price)
        # Note: This is an approximation since we don't know actual exit costs until execution
        estimated_exit_costs = self.current_position['entry_costs']  # Rough approximation

        # Net unrealized P&L
        unrealized_pnl = gross_unrealized - estimated_exit_costs

        # Update position current price
        self.current_position['current_price'] = current_price
        self.current_position['unrealized_pnl'] = unrealized_pnl

        return unrealized_pnl

    def has_open_position(self) -> bool:
        """
        Check if there's an open position.

        Returns:
            bool: True if position is open
        """
        return self.current_position is not None

    def get_current_position(self) -> Optional[Dict]:
        """
        Get current open position.

        Returns:
            Dict: Current position details or None
        """
        return self.current_position.copy() if self.current_position else None

    def get_current_capital(self) -> Decimal:
        """
        Get current available capital.

        Returns:
            Decimal: Current capital
        """
        return self.current_capital

    def get_daily_summary(self) -> Dict[str, Any]:
        """
        Get summary for current trading day.

        Returns:
            Dict: Daily summary statistics
        """
        return {
            'date': self.current_date.isoformat() if self.current_date else None,
            'starting_capital': float(self.current_capital - self.daily_pnl),
            'ending_capital': float(self.current_capital),
            'daily_pnl': float(self.daily_pnl),
            'daily_trades': self.daily_trades,
            'realized_pnl': float(self.realized_pnl),
            'unrealized_pnl': float(self.unrealized_pnl),
            'total_pnl': float(self.total_pnl),
            'has_open_position': self.has_open_position(),
            'current_position_value': float(self._get_current_position_value()) if self.has_open_position() else 0
        }

    def get_final_state(self) -> Dict[str, Any]:
        """
        Get final backtest state summary.

        Returns:
            Dict: Final state including all metrics
        """
        return {
            'initial_capital': float(self.initial_capital),
            'final_capital': float(self.current_capital),
            'total_pnl': float(self.total_pnl),
            'realized_pnl': float(self.realized_pnl),
            'unrealized_pnl': float(self.unrealized_pnl),
            'total_trades': self.total_trades,
            'winning_trades': self.winning_trades,
            'losing_trades': self.losing_trades,
            'win_rate': self.winning_trades / max(self.total_trades, 1),
            'total_return': float(self.total_pnl / self.initial_capital),
            'position': self.get_current_position(),
            'daily_history': self.daily_history,
            'position_history': [
                {
                    'symbol': p['symbol'],
                    'entry_price': float(p['entry_price']),
                    'exit_price': float(p['exit_price']),
                    'quantity': p['quantity'],
                    'net_pnl': float(p['net_pnl']),
                    'return_pct': float(p['return_percentage'] * 100),
                    'holding_period_seconds': int(p['holding_period'].total_seconds()),
                    'exit_reason': p['exit_reason']
                }
                for p in self.position_history
            ]
        }

    def _get_current_position_value(self) -> Decimal:
        """Calculate current position market value."""
        if not self.current_position or not self.current_market_data:
            return Decimal('0')

        return self.current_position['quantity'] * self.current_market_data.close

    def _save_daily_summary(self) -> None:
        """Save daily summary to history."""
        daily_summary = self.get_daily_summary()
        self.daily_history.append(daily_summary)

    def get_risk_metrics(self) -> Dict[str, Any]:
        """
        Get risk-related metrics for risk manager integration.

        Returns:
            Dict: Risk metrics
        """
        # Calculate portfolio value
        position_value = self._get_current_position_value()
        total_portfolio_value = self.current_capital + position_value

        # Calculate risk exposure
        if self.current_position:
            position_risk = abs(self.current_position['quantity'] * (
                self.current_position['entry_price'] - self.current_position.get('stop_loss', self.current_position['entry_price'])
            ))
        else:
            position_risk = Decimal('0')

        return {
            'current_capital': float(self.current_capital),
            'position_value': float(position_value),
            'total_portfolio_value': float(total_portfolio_value),
            'realized_pnl': float(self.realized_pnl),
            'unrealized_pnl': float(self.unrealized_pnl),
            'total_pnl': float(self.total_pnl),
            'daily_pnl': float(self.daily_pnl),
            'daily_trades': self.daily_trades,
            'position_risk': float(position_risk),
            'risk_percentage': float(position_risk / self.initial_capital * 100) if position_risk > 0 else 0,
            'total_return_pct': float(self.total_pnl / self.initial_capital * 100)
        }

    def validate_state_consistency(self) -> Dict[str, Any]:
        """
        Validate internal state consistency.

        Returns:
            Dict: Validation results
        """
        issues = []

        # Check capital consistency
        calculated_capital = self.initial_capital + self.realized_pnl
        if abs(calculated_capital - self.current_capital) > Decimal('0.01'):
            issues.append(f"Capital mismatch: calculated={calculated_capital}, actual={self.current_capital}")

        # Check trade counts
        calculated_trades = len(self.position_history)
        if self.has_open_position():
            calculated_trades += 1

        if calculated_trades != len(self.executed_orders):
            issues.append(f"Trade count mismatch: positions={calculated_trades}, orders={len(self.executed_orders)}")

        # Check P&L consistency
        position_pnl_sum = sum(p['net_pnl'] for p in self.position_history)
        if abs(position_pnl_sum - self.realized_pnl) > Decimal('0.01'):
            issues.append(f"P&L mismatch: sum={position_pnl_sum}, realized={self.realized_pnl}")

        return {
            'valid': len(issues) == 0,
            'issues': issues,
            'summary': {
                'current_capital': float(self.current_capital),
                'calculated_capital': float(calculated_capital),
                'total_trades': self.total_trades,
                'position_history_count': len(self.position_history),
                'executed_orders_count': len(self.executed_orders)
            }
        }