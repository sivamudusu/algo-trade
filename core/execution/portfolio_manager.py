"""
Portfolio Manager - Real-time Portfolio State Tracking.

This module manages real-time portfolio state including positions, cash balance,
P&L calculation, and portfolio value tracking during live trading sessions.

Key Features:
- Real-time position tracking
- Cash balance management
- Unrealized P&L calculation
- Portfolio value computation
- Position aggregation and reporting
- Integration with market data for price updates

Design Principles:
- Real-time updates: Instant position and P&L updates
- Accuracy: Precise decimal calculations for financial data
- Thread safety: Safe concurrent access
- State persistence: Portfolio state survives disconnections
"""

import logging
from datetime import datetime, date
from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, List, Optional, Any
from threading import Lock
from collections import defaultdict

from core.models.trading import Position, PositionStatus
from core.models.market_data import MarketData

logger = logging.getLogger(__name__)


class PortfolioManager:
    """
    Real-time portfolio state management.

    Tracks cash, positions, and portfolio value in real-time during
    trading sessions with accurate P&L calculations.
    """

    def __init__(self):
        """Initialize portfolio manager."""
        # Portfolio state
        self.cash_balance = Decimal('0')
        self.initial_capital = Decimal('0')
        self.positions: Dict[str, Position] = {}  # symbol -> Position

        # Market data cache for P&L calculation
        self.current_prices: Dict[str, Decimal] = {}  # symbol -> current_price

        # Session tracking
        self.session_start_time = None
        self.session_date = None

        # Portfolio metrics cache
        self._portfolio_value_cache = None
        self._total_pnl_cache = None
        self._last_cache_update = None

        # Statistics
        self.portfolio_statistics = {
            'total_trades': 0,
            'winning_trades': 0,
            'losing_trades': 0,
            'total_realized_pnl': Decimal('0'),
            'total_unrealized_pnl': Decimal('0'),
            'max_portfolio_value': Decimal('0'),
            'min_portfolio_value': Decimal('0')
        }

        # Thread safety
        self._lock = Lock()

        logger.info("PortfolioManager initialized")

    def initialize(self, initial_capital: Decimal, session_date: date = None) -> None:
        """
        Initialize portfolio for a new trading session.

        Args:
            initial_capital: Starting capital
            session_date: Trading session date
        """
        with self._lock:
            self.initial_capital = initial_capital
            self.cash_balance = initial_capital
            self.session_date = session_date or date.today()
            self.session_start_time = datetime.utcnow()

            # Clear previous session data
            self.positions.clear()
            self.current_prices.clear()
            self._clear_cache()

            # Reset statistics
            self.portfolio_statistics = {
                'total_trades': 0,
                'winning_trades': 0,
                'losing_trades': 0,
                'total_realized_pnl': Decimal('0'),
                'total_unrealized_pnl': Decimal('0'),
                'max_portfolio_value': initial_capital,
                'min_portfolio_value': initial_capital
            }

            logger.info(f"Portfolio initialized with capital: {initial_capital}")

    def add_position(
        self,
        symbol: str,
        quantity: int,
        entry_price: Decimal,
        order_id: str,
        stop_loss_price: Optional[Decimal] = None,
        target_price: Optional[Decimal] = None
    ) -> None:
        """
        Add a new position to the portfolio.

        Args:
            symbol: Trading symbol
            quantity: Number of shares/units
            entry_price: Entry price per unit
            order_id: Related order ID
            stop_loss_price: Stop loss price (optional)
            target_price: Target price (optional)
        """
        with self._lock:
            if symbol in self.positions and self.positions[symbol].status == PositionStatus.OPEN:
                # Position already exists - update it (average down/up)
                existing_position = self.positions[symbol]
                self._update_existing_position(existing_position, quantity, entry_price)
            else:
                # Create new position
                position = Position()
                position.symbol = symbol
                position.quantity = quantity
                position.entry_price = entry_price
                position.current_price = entry_price  # Initial current price
                position.entry_timestamp = datetime.utcnow()
                position.stop_loss_price = stop_loss_price
                position.target_price = target_price
                position.status = PositionStatus.OPEN
                position.entry_order_id = order_id

                # Calculate initial values
                position.entry_value = quantity * entry_price
                position.unrealized_pnl = Decimal('0')

                # Deduct cash for the purchase
                purchase_cost = quantity * entry_price
                self.cash_balance -= purchase_cost

                self.positions[symbol] = position

                logger.info(f"New position added: {quantity} {symbol} at {entry_price}")

            # Update portfolio statistics
            self.portfolio_statistics['total_trades'] += 1
            self._clear_cache()

    def reduce_position(
        self,
        symbol: str,
        quantity: int,
        exit_price: Decimal,
        order_id: str,
        exit_reason: str = 'manual'
    ) -> Optional[Decimal]:
        """
        Reduce or close a position.

        Args:
            symbol: Trading symbol
            quantity: Quantity to sell/close
            exit_price: Exit price per unit
            order_id: Related order ID
            exit_reason: Reason for exit

        Returns:
            Decimal: Realized P&L from this exit, or None if position not found
        """
        with self._lock:
            if symbol not in self.positions:
                logger.warning(f"Cannot reduce position for {symbol} - position not found")
                return None

            position = self.positions[symbol]
            if position.status != PositionStatus.OPEN:
                logger.warning(f"Cannot reduce position for {symbol} - position not open")
                return None

            if quantity > position.quantity:
                logger.warning(f"Cannot reduce position for {symbol} - "
                             f"requested {quantity} > current {position.quantity}")
                return None

            # Calculate realized P&L for this exit
            realized_pnl = (exit_price - position.entry_price) * quantity

            if quantity == position.quantity:
                # Fully closing position
                position.status = PositionStatus.CLOSED
                position.exit_timestamp = datetime.utcnow()
                position.exit_price = exit_price
                position.exit_order_id = order_id
                position.exit_reason = exit_reason
                position.realized_pnl = realized_pnl
                position.quantity = 0
                position.unrealized_pnl = Decimal('0')

                logger.info(f"Position fully closed: {symbol}, realized P&L: {realized_pnl}")
            else:
                # Partially closing position
                position.quantity -= quantity

                logger.info(f"Position partially closed: {symbol}, "
                           f"sold {quantity}, remaining {position.quantity}")

            # Update cash balance with proceeds
            gross_proceeds = quantity * exit_price
            self.cash_balance += gross_proceeds

            # Update portfolio statistics
            self.portfolio_statistics['total_realized_pnl'] += realized_pnl
            if realized_pnl > 0:
                self.portfolio_statistics['winning_trades'] += 1
            else:
                self.portfolio_statistics['losing_trades'] += 1

            self._clear_cache()
            return realized_pnl

    def update_market_prices(self, price_updates: Dict[str, Decimal]) -> None:
        """
        Update current market prices for positions.

        Args:
            price_updates: Dictionary of symbol -> current_price
        """
        with self._lock:
            # Update price cache
            self.current_prices.update(price_updates)

            # Update position unrealized P&L
            for symbol, current_price in price_updates.items():
                if symbol in self.positions:
                    position = self.positions[symbol]
                    if position.status == PositionStatus.OPEN:
                        position.current_price = current_price
                        position.unrealized_pnl = (current_price - position.entry_price) * position.quantity

            # Update portfolio statistics
            total_unrealized_pnl = sum(
                pos.unrealized_pnl for pos in self.positions.values()
                if pos.status == PositionStatus.OPEN
            )
            self.portfolio_statistics['total_unrealized_pnl'] = total_unrealized_pnl

            # Update portfolio value extremes
            portfolio_value = self._get_total_value_unlocked()
            if portfolio_value > self.portfolio_statistics['max_portfolio_value']:
                self.portfolio_statistics['max_portfolio_value'] = portfolio_value
            if portfolio_value < self.portfolio_statistics['min_portfolio_value']:
                self.portfolio_statistics['min_portfolio_value'] = portfolio_value

            self._clear_cache()

    def deduct_cash(self, amount: Decimal, description: str = "Trade execution") -> bool:
        """
        Deduct cash from portfolio balance.

        Args:
            amount: Amount to deduct (positive value)
            description: Description for the deduction

        Returns:
            bool: True if deduction successful, False if insufficient cash
        """
        with self._lock:
            if amount > self.cash_balance:
                logger.warning(f"Insufficient cash: requested {amount}, available {self.cash_balance}")
                return False

            self.cash_balance -= amount
            logger.debug(f"Cash deducted: {amount} for {description}")
            self._clear_cache()
            return True

    def add_cash(self, amount: Decimal, description: str = "Trade settlement") -> None:
        """
        Add cash to portfolio balance.

        Args:
            amount: Amount to add (positive value)
            description: Description for the addition
        """
        with self._lock:
            self.cash_balance += amount
            logger.debug(f"Cash added: {amount} for {description}")
            self._clear_cache()

    def get_cash_balance(self) -> Decimal:
        """
        Get current cash balance.

        Returns:
            Decimal: Available cash balance
        """
        with self._lock:
            return self.cash_balance

    def get_total_value(self) -> Decimal:
        """
        Get total portfolio value (cash + positions).

        Returns:
            Decimal: Total portfolio value
        """
        with self._lock:
            if self._portfolio_value_cache is not None:
                return self._portfolio_value_cache

            position_value = sum(
                pos.current_value for pos in self.positions.values()
                if pos.status == PositionStatus.OPEN
            )

            total_value = self.cash_balance + position_value
            self._portfolio_value_cache = total_value
            self._last_cache_update = datetime.utcnow()

            return total_value

    def get_total_pnl(self) -> Decimal:
        """
        Get total P&L (realized + unrealized).

        Returns:
            Decimal: Total P&L
        """
        with self._lock:
            if self._total_pnl_cache is not None:
                return self._total_pnl_cache

            realized_pnl = self.portfolio_statistics['total_realized_pnl']
            unrealized_pnl = sum(
                pos.unrealized_pnl for pos in self.positions.values()
                if pos.status == PositionStatus.OPEN
            )

            total_pnl = realized_pnl + unrealized_pnl
            self._total_pnl_cache = total_pnl

            return total_pnl

    def get_open_positions(self) -> List[Position]:
        """
        Get all open positions.

        Returns:
            List[Position]: List of open positions
        """
        with self._lock:
            return [
                pos for pos in self.positions.values()
                if pos.status == PositionStatus.OPEN
            ]

    def get_closed_positions(self) -> List[Position]:
        """
        Get all closed positions.

        Returns:
            List[Position]: List of closed positions
        """
        with self._lock:
            return [
                pos for pos in self.positions.values()
                if pos.status == PositionStatus.CLOSED
            ]

    def get_position(self, symbol: str) -> Optional[Position]:
        """
        Get position for a specific symbol.

        Args:
            symbol: Trading symbol

        Returns:
            Position: Position object or None if not found
        """
        with self._lock:
            return self.positions.get(symbol)

    def has_open_position(self, symbol: str = None) -> bool:
        """
        Check if there are open positions.

        Args:
            symbol: Optional symbol to check specifically

        Returns:
            bool: True if open positions exist
        """
        with self._lock:
            if symbol:
                position = self.positions.get(symbol)
                return position is not None and position.status == PositionStatus.OPEN

            return any(
                pos.status == PositionStatus.OPEN
                for pos in self.positions.values()
            )

    def get_open_position_count(self) -> int:
        """
        Get count of open positions.

        Returns:
            int: Number of open positions
        """
        with self._lock:
            return sum(
                1 for pos in self.positions.values()
                if pos.status == PositionStatus.OPEN
            )

    def get_position_exposure(self) -> Dict[str, Decimal]:
        """
        Get position exposure by symbol.

        Returns:
            Dict[str, Decimal]: Symbol -> current market value
        """
        with self._lock:
            exposure = {}
            for symbol, position in self.positions.items():
                if position.status == PositionStatus.OPEN:
                    exposure[symbol] = position.current_value
            return exposure

    def get_portfolio_summary(self) -> Dict[str, Any]:
        """
        Get comprehensive portfolio summary.

        Returns:
            Dict: Portfolio summary with all key metrics
        """
        with self._lock:
            open_positions = self._get_open_positions_unlocked()
            closed_positions = self._get_closed_positions_unlocked()
            total_portfolio_value = self._get_total_value_unlocked()
            total_pnl = self._get_total_pnl_unlocked()

            return {
                'session_date': self.session_date.isoformat() if self.session_date else None,
                'initial_capital': float(self.initial_capital),
                'cash_balance': float(self.cash_balance),
                'total_portfolio_value': float(total_portfolio_value),
                'total_pnl': float(total_pnl),
                'total_return_pct': float(total_pnl / self.initial_capital * 100) if self.initial_capital > 0 else 0.0,
                'realized_pnl': float(self.portfolio_statistics['total_realized_pnl']),
                'unrealized_pnl': float(self.portfolio_statistics['total_unrealized_pnl']),
                'open_positions_count': len(open_positions),
                'closed_positions_count': len(closed_positions),
                'open_positions': [
                    {
                        'symbol': pos.symbol,
                        'quantity': pos.quantity,
                        'entry_price': float(pos.entry_price),
                        'current_price': float(pos.current_price),
                        'current_value': float(pos.current_value),
                        'unrealized_pnl': float(pos.unrealized_pnl),
                        'unrealized_pnl_pct': float(pos.unrealized_pnl / pos.entry_value * 100) if pos.entry_value > 0 else 0
                    }
                    for pos in open_positions
                ],
                'statistics': {
                    'total_trades': self.portfolio_statistics['total_trades'],
                    'winning_trades': self.portfolio_statistics['winning_trades'],
                    'losing_trades': self.portfolio_statistics['losing_trades'],
                    'win_rate': (self.portfolio_statistics['winning_trades'] /
                                max(self.portfolio_statistics['total_trades'], 1)) * 100,
                    'max_portfolio_value': float(self.portfolio_statistics['max_portfolio_value']),
                    'min_portfolio_value': float(self.portfolio_statistics['min_portfolio_value']),
                    'max_drawdown_pct': float((self.portfolio_statistics['max_portfolio_value'] -
                                             self.portfolio_statistics['min_portfolio_value']) /
                                            self.portfolio_statistics['max_portfolio_value'] * 100) if self.portfolio_statistics['max_portfolio_value'] > 0 else 0.0
                }
            }

    def _update_existing_position(
        self,
        existing_position: Position,
        additional_quantity: int,
        additional_entry_price: Decimal
    ) -> None:
        """
        Update existing position with additional quantity (averaging).

        Args:
            existing_position: Current position
            additional_quantity: Additional quantity to add
            additional_entry_price: Entry price for additional quantity
        """
        # Calculate new average entry price
        total_value = (existing_position.quantity * existing_position.entry_price +
                      additional_quantity * additional_entry_price)
        total_quantity = existing_position.quantity + additional_quantity

        new_avg_price = total_value / total_quantity

        # Update position
        existing_position.quantity = total_quantity
        existing_position.entry_price = new_avg_price.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
        existing_position.entry_value = total_value

        # Deduct cash for additional purchase
        additional_cost = additional_quantity * additional_entry_price
        self.cash_balance -= additional_cost

        # Recalculate unrealized P&L
        existing_position.unrealized_pnl = (
            (existing_position.current_price - existing_position.entry_price) * existing_position.quantity
        )

        logger.info(f"Position updated: {total_quantity} {existing_position.symbol} "
                   f"at avg price {existing_position.entry_price}")

    def _clear_cache(self) -> None:
        """Clear cached calculations."""
        self._portfolio_value_cache = None
        self._total_pnl_cache = None
        self._last_cache_update = None

    def validate_portfolio_state(self) -> Dict[str, Any]:
        """
        Validate portfolio state consistency.

        Returns:
            Dict: Validation results
        """
        with self._lock:
            issues = []

            # Check portfolio value calculation
            manual_portfolio_value = self.cash_balance + sum(
                pos.current_value for pos in self.positions.values()
                if pos.status == PositionStatus.OPEN
            )

            calculated_portfolio_value = self._get_total_value_unlocked()
            if abs(manual_portfolio_value - calculated_portfolio_value) > Decimal('0.01'):
                issues.append(f"Portfolio value mismatch: manual={manual_portfolio_value}, "
                             f"calculated={calculated_portfolio_value}")

            # Check P&L consistency
            manual_total_pnl = (
                self.portfolio_statistics['total_realized_pnl'] +
                sum(pos.unrealized_pnl for pos in self.positions.values()
                    if pos.status == PositionStatus.OPEN)
            )

            if abs(manual_total_pnl - self._get_total_pnl_unlocked()) > Decimal('0.01'):
                issues.append(f"P&L calculation mismatch")

            # Check position value consistency
            for position in self.positions.values():
                if position.status == PositionStatus.OPEN:
                    expected_value = position.quantity * position.current_price
                    if abs(expected_value - position.current_value) > Decimal('0.01'):
                        issues.append(f"Position value mismatch for {position.symbol}")

            return {
                'valid': len(issues) == 0,
                'issues': issues,
                'portfolio_value': float(manual_portfolio_value),
                'total_pnl': float(manual_total_pnl)
            }

    def _get_total_value_unlocked(self) -> Decimal:
        """Get total portfolio value without acquiring lock (internal use)."""
        if self._portfolio_value_cache is not None:
            return self._portfolio_value_cache

        position_value = sum(
            pos.current_value for pos in self.positions.values()
            if pos.status == PositionStatus.OPEN
        )

        total_value = self.cash_balance + position_value
        self._portfolio_value_cache = total_value
        self._last_cache_update = datetime.utcnow()

        return total_value

    def _get_total_pnl_unlocked(self) -> Decimal:
        """Get total P&L without acquiring lock (internal use)."""
        if self._total_pnl_cache is not None:
            return self._total_pnl_cache

        realized_pnl = self.portfolio_statistics['total_realized_pnl']
        unrealized_pnl = sum(
            pos.unrealized_pnl for pos in self.positions.values()
            if pos.status == PositionStatus.OPEN
        )

        total_pnl = realized_pnl + unrealized_pnl
        self._total_pnl_cache = total_pnl

        return total_pnl

    def _get_open_positions_unlocked(self) -> List[Position]:
        """Get open positions without acquiring lock (internal use)."""
        return [
            pos for pos in self.positions.values()
            if pos.status == PositionStatus.OPEN
        ]

    def _get_closed_positions_unlocked(self) -> List[Position]:
        """Get closed positions without acquiring lock (internal use)."""
        return [
            pos for pos in self.positions.values()
            if pos.status == PositionStatus.CLOSED
        ]