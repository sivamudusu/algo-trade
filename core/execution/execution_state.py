"""
Execution State - Comprehensive State Management for Trading Sessions.

This module manages the complete state of a live trading session including
order tracking, portfolio snapshots, performance metrics, and session lifecycle.

Key Features:
- Trading session state tracking
- Real-time portfolio snapshots
- Order execution history
- Performance metrics calculation
- State persistence and recovery
- Integration with risk management

Design Principles:
- Complete audit trail: Track every state change
- Session isolation: Each session has independent state
- Performance tracking: Real-time metrics calculation
- State recovery: Ability to resume from saved state
"""

import logging
from datetime import datetime, date, timedelta
from decimal import Decimal
from typing import Dict, List, Optional, Any
from enum import Enum
from dataclasses import dataclass, asdict
import json

from core.models.market_data import MarketData
from core.models.trading import Order, OrderStatus

logger = logging.getLogger(__name__)


class SessionStatus(Enum):
    """Trading session status enumeration."""
    INITIALIZING = "initializing"
    ACTIVE = "active"
    PAUSED = "paused"
    ENDING = "ending"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass
class PortfolioSnapshot:
    """Portfolio state snapshot at a point in time."""
    timestamp: datetime
    cash_balance: Decimal
    total_portfolio_value: Decimal
    realized_pnl: Decimal
    unrealized_pnl: Decimal
    total_pnl: Decimal
    open_positions_count: int
    market_data_symbol: Optional[str] = None
    market_data_price: Optional[Decimal] = None

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        data = asdict(self)
        # Convert Decimal to float for JSON serialization
        for key, value in data.items():
            if isinstance(value, Decimal):
                data[key] = float(value)
            elif isinstance(value, datetime):
                data[key] = value.isoformat()
        return data


@dataclass
class OrderEvent:
    """Order lifecycle event tracking."""
    timestamp: datetime
    order_id: str
    event_type: str  # 'created', 'submitted', 'filled', 'rejected', 'cancelled'
    details: Dict[str, Any]

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        data = asdict(self)
        data['timestamp'] = self.timestamp.isoformat()
        return data


class ExecutionState:
    """
    Comprehensive state management for trading sessions.

    Tracks all aspects of a trading session including orders, portfolio
    snapshots, performance metrics, and session lifecycle.
    """

    def __init__(self):
        """Initialize execution state."""
        # Session information
        self.session_id = None
        self.session_date = None
        self.session_start_time = None
        self.session_end_time = None
        self.status = SessionStatus.INITIALIZING
        self.initial_capital = Decimal('0')

        # State tracking
        self.portfolio_snapshots: List[PortfolioSnapshot] = []
        self.order_events: List[OrderEvent] = []
        self.market_data_updates: List[Dict[str, Any]] = []

        # Performance tracking
        self.session_metrics = {
            'orders_submitted': 0,
            'orders_filled': 0,
            'orders_rejected': 0,
            'positions_opened': 0,
            'positions_closed': 0,
            'max_portfolio_value': Decimal('0'),
            'min_portfolio_value': Decimal('0'),
            'peak_unrealized_pnl': Decimal('0'),
            'worst_unrealized_pnl': Decimal('0'),
            'total_market_data_updates': 0
        }

        # Current state cache
        self.current_market_data = None
        self.last_snapshot_time = None

        logger.info("ExecutionState initialized")

    def initialize(self, initial_capital: Decimal, session_date: date) -> None:
        """
        Initialize state for new trading session.

        Args:
            initial_capital: Starting capital
            session_date: Trading session date
        """
        self.session_id = self._generate_session_id(session_date)
        self.session_date = session_date
        self.session_start_time = datetime.utcnow()
        self.initial_capital = initial_capital
        self.status = SessionStatus.ACTIVE

        # Initialize metrics
        self.session_metrics['max_portfolio_value'] = initial_capital
        self.session_metrics['min_portfolio_value'] = initial_capital

        # Create initial portfolio snapshot
        initial_snapshot = PortfolioSnapshot(
            timestamp=self.session_start_time,
            cash_balance=initial_capital,
            total_portfolio_value=initial_capital,
            realized_pnl=Decimal('0'),
            unrealized_pnl=Decimal('0'),
            total_pnl=Decimal('0'),
            open_positions_count=0
        )

        self.portfolio_snapshots.append(initial_snapshot)
        self.last_snapshot_time = self.session_start_time

        logger.info(f"Trading session initialized: {self.session_id}")

    def update_current_market_data(self, market_data: MarketData) -> None:
        """
        Update current market data.

        Args:
            market_data: Latest market data
        """
        self.current_market_data = market_data
        self.session_metrics['total_market_data_updates'] += 1

        # Store market data update (limit storage to prevent memory issues)
        if len(self.market_data_updates) < 1000:  # Keep last 1000 updates
            self.market_data_updates.append({
                'timestamp': datetime.utcnow().isoformat(),
                'symbol': market_data.symbol,
                'price': float(market_data.close),
                'volume': market_data.volume
            })
        else:
            # Remove oldest and add newest
            self.market_data_updates.pop(0)
            self.market_data_updates.append({
                'timestamp': datetime.utcnow().isoformat(),
                'symbol': market_data.symbol,
                'price': float(market_data.close),
                'volume': market_data.volume
            })

    def record_order_submitted(self, order: Order) -> None:
        """
        Record order submission event.

        Args:
            order: Submitted order
        """
        self.session_metrics['orders_submitted'] += 1

        event = OrderEvent(
            timestamp=datetime.utcnow(),
            order_id=order.client_order_id,
            event_type='submitted',
            details={
                'symbol': order.symbol,
                'side': order.side.value if order.side else None,
                'quantity': order.quantity,
                'price': float(order.price) if order.price else None,
                'order_type': order.order_type.value if order.order_type else None,
                'broker_order_id': order.broker_order_id
            }
        )

        self.order_events.append(event)
        logger.debug(f"Order submission recorded: {order.client_order_id}")

    def record_order_filled(self, order: Order) -> None:
        """
        Record order fill event.

        Args:
            order: Filled order
        """
        if order.status == OrderStatus.FILLED:
            self.session_metrics['orders_filled'] += 1

        # Determine if this opened or closed a position
        if order.side and 'BUY' in order.side.value:
            self.session_metrics['positions_opened'] += 1
        else:
            self.session_metrics['positions_closed'] += 1

        event = OrderEvent(
            timestamp=datetime.utcnow(),
            order_id=order.client_order_id,
            event_type='filled' if order.status == OrderStatus.FILLED else 'partially_filled',
            details={
                'symbol': order.symbol,
                'filled_quantity': order.filled_quantity,
                'filled_price': float(order.filled_price) if order.filled_price else None,
                'fill_timestamp': order.filled_at.isoformat() if order.filled_at else None
            }
        )

        self.order_events.append(event)
        logger.debug(f"Order fill recorded: {order.client_order_id}")

    def record_order_rejected(self, order: Order, reason: str) -> None:
        """
        Record order rejection event.

        Args:
            order: Rejected order
            reason: Rejection reason
        """
        self.session_metrics['orders_rejected'] += 1

        event = OrderEvent(
            timestamp=datetime.utcnow(),
            order_id=order.client_order_id,
            event_type='rejected',
            details={
                'symbol': order.symbol,
                'reason': reason,
                'original_quantity': order.quantity,
                'original_price': float(order.price) if order.price else None
            }
        )

        self.order_events.append(event)
        logger.debug(f"Order rejection recorded: {order.client_order_id}")

    def take_portfolio_snapshot(
        self,
        cash_balance: Decimal,
        total_portfolio_value: Decimal,
        realized_pnl: Decimal,
        unrealized_pnl: Decimal,
        total_pnl: Decimal,
        open_positions_count: int
    ) -> None:
        """
        Take a portfolio state snapshot.

        Args:
            cash_balance: Current cash balance
            total_portfolio_value: Total portfolio value
            realized_pnl: Realized P&L
            unrealized_pnl: Unrealized P&L
            total_pnl: Total P&L
            open_positions_count: Number of open positions
        """
        snapshot = PortfolioSnapshot(
            timestamp=datetime.utcnow(),
            cash_balance=cash_balance,
            total_portfolio_value=total_portfolio_value,
            realized_pnl=realized_pnl,
            unrealized_pnl=unrealized_pnl,
            total_pnl=total_pnl,
            open_positions_count=open_positions_count
        )

        # Add current market data if available
        if self.current_market_data:
            snapshot.market_data_symbol = self.current_market_data.symbol
            snapshot.market_data_price = self.current_market_data.close

        self.portfolio_snapshots.append(snapshot)
        self.last_snapshot_time = snapshot.timestamp

        # Update session metrics
        if total_portfolio_value > self.session_metrics['max_portfolio_value']:
            self.session_metrics['max_portfolio_value'] = total_portfolio_value

        if total_portfolio_value < self.session_metrics['min_portfolio_value']:
            self.session_metrics['min_portfolio_value'] = total_portfolio_value

        if unrealized_pnl > self.session_metrics['peak_unrealized_pnl']:
            self.session_metrics['peak_unrealized_pnl'] = unrealized_pnl

        if unrealized_pnl < self.session_metrics['worst_unrealized_pnl']:
            self.session_metrics['worst_unrealized_pnl'] = unrealized_pnl

        logger.debug(f"Portfolio snapshot taken: value={total_portfolio_value}, pnl={total_pnl}")

    def end_session(self) -> None:
        """Mark session as ended."""
        self.status = SessionStatus.ENDING
        self.session_end_time = datetime.utcnow()
        logger.info(f"Trading session ended: {self.session_id}")

    def complete_session(self, final_portfolio_state: Dict[str, Any]) -> None:
        """
        Complete session with final state.

        Args:
            final_portfolio_state: Final portfolio state
        """
        self.status = SessionStatus.COMPLETED

        # Take final portfolio snapshot
        if 'total_portfolio_value' in final_portfolio_state:
            self.take_portfolio_snapshot(
                cash_balance=Decimal(str(final_portfolio_state.get('cash_balance', 0))),
                total_portfolio_value=Decimal(str(final_portfolio_state.get('total_portfolio_value', 0))),
                realized_pnl=Decimal(str(final_portfolio_state.get('realized_pnl', 0))),
                unrealized_pnl=Decimal(str(final_portfolio_state.get('unrealized_pnl', 0))),
                total_pnl=Decimal(str(final_portfolio_state.get('total_pnl', 0))),
                open_positions_count=final_portfolio_state.get('open_positions_count', 0)
            )

        logger.info(f"Trading session completed: {self.session_id}")

    def get_session_summary(self) -> Dict[str, Any]:
        """
        Get comprehensive session summary.

        Returns:
            Dict: Session summary with all metrics
        """
        session_duration = None
        if self.session_start_time:
            end_time = self.session_end_time or datetime.utcnow()
            session_duration = (end_time - self.session_start_time).total_seconds()

        # Calculate performance metrics
        latest_snapshot = self.portfolio_snapshots[-1] if self.portfolio_snapshots else None

        return {
            'session_info': {
                'session_id': self.session_id,
                'session_date': self.session_date.isoformat() if self.session_date else None,
                'start_time': self.session_start_time.isoformat() if self.session_start_time else None,
                'end_time': self.session_end_time.isoformat() if self.session_end_time else None,
                'duration_seconds': session_duration,
                'status': self.status.value,
                'initial_capital': float(self.initial_capital)
            },
            'session_metrics': {
                **{k: float(v) if isinstance(v, Decimal) else v
                   for k, v in self.session_metrics.items()},
                'total_snapshots': len(self.portfolio_snapshots),
                'total_order_events': len(self.order_events)
            },
            'performance': {
                'final_portfolio_value': float(latest_snapshot.total_portfolio_value) if latest_snapshot else 0,
                'total_return': float(latest_snapshot.total_pnl) if latest_snapshot else 0,
                'total_return_pct': float(latest_snapshot.total_pnl / self.initial_capital * 100) if latest_snapshot and self.initial_capital > 0 else 0,
                'max_drawdown': float((self.session_metrics['max_portfolio_value'] - self.session_metrics['min_portfolio_value']) / self.session_metrics['max_portfolio_value'] * 100),
                'peak_unrealized_pnl': float(self.session_metrics['peak_unrealized_pnl']),
                'worst_unrealized_pnl': float(self.session_metrics['worst_unrealized_pnl'])
            } if latest_snapshot else {}
        }

    def get_final_session_state(self) -> Dict[str, Any]:
        """
        Get final session state for persistence.

        Returns:
            Dict: Complete session state for storage/recovery
        """
        return {
            'session_summary': self.get_session_summary(),
            'portfolio_snapshots': [snapshot.to_dict() for snapshot in self.portfolio_snapshots],
            'order_events': [event.to_dict() for event in self.order_events],
            'market_data_updates': self.market_data_updates,
            'current_market_data': {
                'symbol': self.current_market_data.symbol,
                'price': float(self.current_market_data.close),
                'timestamp': self.current_market_data.timestamp.isoformat()
            } if self.current_market_data else None
        }

    def get_order_timeline(self) -> List[Dict[str, Any]]:
        """
        Get chronological order event timeline.

        Returns:
            List[Dict]: Ordered timeline of order events
        """
        return [event.to_dict() for event in sorted(self.order_events, key=lambda x: x.timestamp)]

    def get_portfolio_performance_timeline(self) -> List[Dict[str, Any]]:
        """
        Get portfolio performance over time.

        Returns:
            List[Dict]: Portfolio snapshots over time
        """
        return [snapshot.to_dict() for snapshot in self.portfolio_snapshots]

    def get_recent_activity(self, minutes: int = 30) -> Dict[str, Any]:
        """
        Get recent activity summary.

        Args:
            minutes: Number of minutes to look back

        Returns:
            Dict: Recent activity summary
        """
        cutoff_time = datetime.utcnow() - timedelta(minutes=minutes)

        recent_orders = [
            event for event in self.order_events
            if event.timestamp >= cutoff_time
        ]

        recent_snapshots = [
            snapshot for snapshot in self.portfolio_snapshots
            if snapshot.timestamp >= cutoff_time
        ]

        recent_market_updates = [
            update for update in self.market_data_updates
            if datetime.fromisoformat(update['timestamp']) >= cutoff_time
        ]

        return {
            'timeframe_minutes': minutes,
            'recent_orders': len(recent_orders),
            'recent_snapshots': len(recent_snapshots),
            'recent_market_updates': len(recent_market_updates),
            'order_events': [event.to_dict() for event in recent_orders],
            'latest_snapshot': recent_snapshots[-1].to_dict() if recent_snapshots else None
        }

    def _generate_session_id(self, session_date: date) -> str:
        """
        Generate unique session ID.

        Args:
            session_date: Session date

        Returns:
            str: Unique session identifier
        """
        date_str = session_date.strftime("%Y%m%d")
        timestamp = datetime.utcnow().strftime("%H%M%S")
        return f"SESSION_{date_str}_{timestamp}"

    def export_session_data(self, file_path: str) -> None:
        """
        Export complete session data to file.

        Args:
            file_path: Path to export file
        """
        try:
            session_data = self.get_final_session_state()

            with open(file_path, 'w') as f:
                json.dump(session_data, f, indent=2, default=str)

            logger.info(f"Session data exported to: {file_path}")

        except Exception as e:
            logger.error(f"Failed to export session data: {e}")
            raise

    def load_session_data(self, file_path: str) -> bool:
        """
        Load session data from file.

        Args:
            file_path: Path to session data file

        Returns:
            bool: True if loaded successfully
        """
        try:
            with open(file_path, 'r') as f:
                session_data = json.load(f)

            # Restore session state
            session_summary = session_data.get('session_summary', {})
            session_info = session_summary.get('session_info', {})

            self.session_id = session_info.get('session_id')
            if session_info.get('session_date'):
                self.session_date = date.fromisoformat(session_info['session_date'])
            if session_info.get('start_time'):
                self.session_start_time = datetime.fromisoformat(session_info['start_time'])
            if session_info.get('end_time'):
                self.session_end_time = datetime.fromisoformat(session_info['end_time'])

            self.initial_capital = Decimal(str(session_info.get('initial_capital', 0)))
            self.status = SessionStatus(session_info.get('status', 'completed'))

            # Restore metrics
            self.session_metrics.update(session_summary.get('session_metrics', {}))

            logger.info(f"Session data loaded from: {file_path}")
            return True

        except Exception as e:
            logger.error(f"Failed to load session data: {e}")
            return False