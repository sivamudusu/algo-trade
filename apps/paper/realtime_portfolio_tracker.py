"""
Real-Time Portfolio Tracker - Live Portfolio Monitoring and Analysis.

This module provides comprehensive real-time portfolio tracking capabilities
including position monitoring, P&L calculation, performance analysis, and
risk metric computation during live trading sessions.

Key Features:
- Real-time portfolio value tracking
- Position-level P&L monitoring
- Performance metric calculation
- Risk analysis (drawdown, volatility)
- Historical performance tracking
- Event-driven notifications

Design Principles:
- Real-time updates: Instant portfolio updates on market data
- Comprehensive metrics: Track all relevant performance indicators
- Event notifications: Alert on significant portfolio events
- Historical tracking: Maintain complete portfolio history
"""

import logging
from datetime import datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, List, Optional, Any, Callable
import threading
from collections import deque
from dataclasses import dataclass
import statistics

from core.models.market_data import MarketData

logger = logging.getLogger(__name__)


@dataclass
class PortfolioSnapshot:
    """Real-time portfolio snapshot."""
    timestamp: datetime
    total_value: Decimal
    cash_balance: Decimal
    position_value: Decimal
    unrealized_pnl: Decimal
    realized_pnl: Decimal
    total_pnl: Decimal
    positions_count: int
    market_price: Decimal

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            'timestamp': self.timestamp.isoformat(),
            'total_value': float(self.total_value),
            'cash_balance': float(self.cash_balance),
            'position_value': float(self.position_value),
            'unrealized_pnl': float(self.unrealized_pnl),
            'realized_pnl': float(self.realized_pnl),
            'total_pnl': float(self.total_pnl),
            'positions_count': self.positions_count,
            'market_price': float(self.market_price)
        }


@dataclass
class PerformanceMetrics:
    """Portfolio performance metrics."""
    total_return: Decimal
    total_return_pct: Decimal
    annualized_return: Decimal
    volatility: Decimal
    sharpe_ratio: Decimal
    max_drawdown: Decimal
    max_drawdown_pct: Decimal
    calmar_ratio: Decimal
    win_rate: float
    profit_factor: Decimal
    average_win: Decimal
    average_loss: Decimal

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            'total_return': float(self.total_return),
            'total_return_pct': float(self.total_return_pct),
            'annualized_return': float(self.annualized_return),
            'volatility': float(self.volatility),
            'sharpe_ratio': float(self.sharpe_ratio),
            'max_drawdown': float(self.max_drawdown),
            'max_drawdown_pct': float(self.max_drawdown_pct),
            'calmar_ratio': float(self.calmar_ratio),
            'win_rate': self.win_rate,
            'profit_factor': float(self.profit_factor),
            'average_win': float(self.average_win),
            'average_loss': float(self.average_loss)
        }


class RealTimePortfolioTracker:
    """
    Real-time portfolio tracking and analysis engine.

    Provides comprehensive real-time monitoring of portfolio performance
    with detailed metrics calculation and event notifications.
    """

    def __init__(
        self,
        initial_capital: Decimal,
        session_id: str,
        callbacks: Optional[Any] = None,
        snapshot_interval_seconds: int = 5
    ):
        """
        Initialize portfolio tracker.

        Args:
            initial_capital: Starting capital
            session_id: Trading session identifier
            callbacks: Event callbacks
            snapshot_interval_seconds: Interval for portfolio snapshots
        """
        self.initial_capital = initial_capital
        self.session_id = session_id
        self.callbacks = callbacks
        self.snapshot_interval = snapshot_interval_seconds

        # Portfolio state
        self.current_cash = initial_capital
        self.current_positions: Dict[str, Dict[str, Any]] = {}
        self.realized_pnl = Decimal('0')

        # Snapshots and history
        self.snapshots: deque = deque(maxlen=10000)  # Keep last 10k snapshots
        self.last_snapshot_time = None

        # Performance tracking
        self.peak_portfolio_value = initial_capital
        self.valley_portfolio_value = initial_capital
        self.max_drawdown = Decimal('0')
        self.max_drawdown_pct = Decimal('0')

        # Market data cache
        self.current_market_data: Optional[MarketData] = None
        self.price_history: Dict[str, deque] = {}

        # Trade tracking
        self.trade_history: List[Dict[str, Any]] = []
        self.winning_trades = 0
        self.losing_trades = 0
        self.total_trades = 0

        # Thread safety
        self.lock = threading.Lock()

        # Performance calculation cache
        self._metrics_cache: Optional[PerformanceMetrics] = None
        self._metrics_cache_time: Optional[datetime] = None

        logger.info(f"RealTimePortfolioTracker initialized for session {session_id}")

    def update_market_data(self, market_data: MarketData) -> None:
        """
        Update portfolio with new market data.

        Args:
            market_data: Latest market data
        """
        with self.lock:
            self.current_market_data = market_data

            # Update price history
            symbol = market_data.symbol
            if symbol not in self.price_history:
                self.price_history[symbol] = deque(maxlen=1000)  # Keep last 1000 prices

            self.price_history[symbol].append({
                'timestamp': market_data.timestamp,
                'price': market_data.close
            })

            # Update position values if we have positions in this symbol
            if symbol in self.current_positions:
                self._update_position_value(symbol, market_data.close)

            # Take periodic snapshots
            if self._should_take_snapshot():
                self._take_portfolio_snapshot()

            # Check for significant events
            self._check_portfolio_events()

            # Clear metrics cache
            self._metrics_cache = None

    def add_position(
        self,
        symbol: str,
        quantity: int,
        entry_price: Decimal,
        entry_time: datetime,
        trade_id: str
    ) -> None:
        """
        Add a new position to the portfolio.

        Args:
            symbol: Trading symbol
            quantity: Position quantity (positive for long, negative for short)
            entry_price: Entry price
            entry_time: Entry timestamp
            trade_id: Trade identifier
        """
        with self.lock:
            if symbol in self.current_positions:
                # Update existing position (average down/up)
                existing_pos = self.current_positions[symbol]
                total_cost = (existing_pos['quantity'] * existing_pos['avg_entry_price'] +
                             quantity * entry_price)
                total_quantity = existing_pos['quantity'] + quantity
                new_avg_price = total_cost / total_quantity if total_quantity != 0 else Decimal('0')

                existing_pos['quantity'] = total_quantity
                existing_pos['avg_entry_price'] = new_avg_price
                existing_pos['total_cost'] += quantity * entry_price
                existing_pos['trades'].append({
                    'trade_id': trade_id,
                    'quantity': quantity,
                    'entry_price': entry_price,
                    'entry_time': entry_time
                })
            else:
                # New position
                self.current_positions[symbol] = {
                    'symbol': symbol,
                    'quantity': quantity,
                    'avg_entry_price': entry_price,
                    'current_price': entry_price,
                    'total_cost': quantity * entry_price,
                    'market_value': quantity * entry_price,
                    'unrealized_pnl': Decimal('0'),
                    'entry_time': entry_time,
                    'trades': [{
                        'trade_id': trade_id,
                        'quantity': quantity,
                        'entry_price': entry_price,
                        'entry_time': entry_time
                    }]
                }

            # Update cash (assume we spent money to buy the position)
            self.current_cash -= quantity * entry_price

            logger.info(f"Position added: {quantity} {symbol} @ {entry_price}")

            # Notify callbacks
            if self.callbacks:
                self.callbacks.on_position_opened(symbol, {
                    'quantity': quantity,
                    'entry_price': float(entry_price),
                    'trade_id': trade_id
                })

    def close_position(
        self,
        symbol: str,
        quantity: int,
        exit_price: Decimal,
        exit_time: datetime,
        trade_id: str,
        exit_reason: str = "manual"
    ) -> Optional[Decimal]:
        """
        Close part or all of a position.

        Args:
            symbol: Trading symbol
            quantity: Quantity to close (positive number)
            exit_price: Exit price
            exit_time: Exit timestamp
            trade_id: Trade identifier
            exit_reason: Reason for exit

        Returns:
            Decimal: Realized P&L from this exit
        """
        with self.lock:
            if symbol not in self.current_positions:
                logger.warning(f"Cannot close position for {symbol} - no position found")
                return None

            position = self.current_positions[symbol]

            if abs(quantity) > abs(position['quantity']):
                logger.warning(f"Cannot close {quantity} of {symbol} - only {position['quantity']} available")
                return None

            # Calculate realized P&L
            realized_pnl = (exit_price - position['avg_entry_price']) * quantity

            # Update position
            position['quantity'] -= quantity

            # Update cash (we received money from selling)
            self.current_cash += quantity * exit_price

            # Update realized P&L
            self.realized_pnl += realized_pnl

            # Record trade
            trade_record = {
                'trade_id': trade_id,
                'symbol': symbol,
                'quantity': quantity,
                'entry_price': position['avg_entry_price'],
                'exit_price': exit_price,
                'entry_time': position['entry_time'],
                'exit_time': exit_time,
                'realized_pnl': realized_pnl,
                'exit_reason': exit_reason,
                'holding_period_seconds': (exit_time - position['entry_time']).total_seconds()
            }

            self.trade_history.append(trade_record)
            self.total_trades += 1

            if realized_pnl > 0:
                self.winning_trades += 1
            else:
                self.losing_trades += 1

            # Remove position if fully closed
            if position['quantity'] == 0:
                del self.current_positions[symbol]

            logger.info(f"Position closed: {quantity} {symbol} @ {exit_price}, P&L: {realized_pnl}")

            # Notify callbacks
            if self.callbacks:
                self.callbacks.on_position_closed(symbol, trade_record)

            return realized_pnl

    def get_portfolio_value(self) -> Decimal:
        """
        Get current total portfolio value.

        Returns:
            Decimal: Total portfolio value (cash + positions)
        """
        with self.lock:
            position_value = sum(
                pos['market_value'] for pos in self.current_positions.values()
            )
            return self.current_cash + position_value

    def get_total_pnl(self) -> Decimal:
        """
        Get total P&L (realized + unrealized).

        Returns:
            Decimal: Total P&L
        """
        with self.lock:
            unrealized_pnl = sum(
                pos['unrealized_pnl'] for pos in self.current_positions.values()
            )
            return self.realized_pnl + unrealized_pnl

    def get_current_summary(self) -> Dict[str, Any]:
        """
        Get current portfolio summary.

        Returns:
            Dict: Portfolio summary
        """
        with self.lock:
            portfolio_value = self._get_portfolio_value_unlocked()
            total_pnl = self._get_total_pnl_unlocked()
            position_value = sum(pos['market_value'] for pos in self.current_positions.values())

            return {
                'session_id': self.session_id,
                'timestamp': datetime.utcnow().isoformat(),
                'initial_capital': float(self.initial_capital),
                'current_cash': float(self.current_cash),
                'position_value': float(position_value),
                'total_portfolio_value': float(portfolio_value),
                'realized_pnl': float(self.realized_pnl),
                'unrealized_pnl': float(total_pnl - self.realized_pnl),
                'total_pnl': float(total_pnl),
                'total_return_pct': float(total_pnl / self.initial_capital * 100),
                'open_positions_count': len(self.current_positions),
                'total_trades': self.total_trades,
                'win_rate': self.winning_trades / max(self.total_trades, 1) * 100,
                'max_drawdown': float(self.max_drawdown),
                'max_drawdown_pct': float(self.max_drawdown_pct)
            }

    def get_open_positions(self) -> List[Dict[str, Any]]:
        """
        Get all open positions.

        Returns:
            List[Dict]: Open positions details
        """
        with self.lock:
            positions = []
            for symbol, position in self.current_positions.items():
                positions.append({
                    'symbol': symbol,
                    'quantity': position['quantity'],
                    'avg_entry_price': float(position['avg_entry_price']),
                    'current_price': float(position['current_price']),
                    'market_value': float(position['market_value']),
                    'unrealized_pnl': float(position['unrealized_pnl']),
                    'unrealized_pnl_pct': float(
                        position['unrealized_pnl'] / position['total_cost'] * 100
                        if position['total_cost'] > 0 else 0
                    ),
                    'entry_time': position['entry_time'].isoformat(),
                    'holding_period_hours': (
                        datetime.utcnow() - position['entry_time']
                    ).total_seconds() / 3600
                })
            return positions

    def get_performance_analysis(self) -> Dict[str, Any]:
        """
        Get comprehensive performance analysis.

        Returns:
            Dict: Performance metrics and analysis
        """
        with self.lock:
            # Use cached metrics if recent
            if (self._metrics_cache and self._metrics_cache_time and
                datetime.utcnow() - self._metrics_cache_time < timedelta(seconds=30)):
                return {
                    'metrics': self._metrics_cache.to_dict(),
                    'snapshots_count': len(self.snapshots),
                    'trade_history_count': len(self.trade_history),
                    'last_updated': self._metrics_cache_time.isoformat()
                }

            # Calculate performance metrics
            metrics = self._calculate_performance_metrics()
            self._metrics_cache = metrics
            self._metrics_cache_time = datetime.utcnow()

            return {
                'metrics': metrics.to_dict(),
                'snapshots_count': len(self.snapshots),
                'trade_history_count': len(self.trade_history),
                'last_updated': self._metrics_cache_time.isoformat()
            }

    def get_historical_snapshots(self, hours_back: int = 24) -> List[Dict[str, Any]]:
        """
        Get historical portfolio snapshots.

        Args:
            hours_back: Number of hours to look back

        Returns:
            List[Dict]: Historical snapshots
        """
        with self.lock:
            cutoff_time = datetime.utcnow() - timedelta(hours=hours_back)
            return [
                snapshot.to_dict() for snapshot in self.snapshots
                if snapshot.timestamp >= cutoff_time
            ]

    def _update_position_value(self, symbol: str, current_price: Decimal) -> None:
        """Update position value with new market price."""
        if symbol in self.current_positions:
            position = self.current_positions[symbol]
            position['current_price'] = current_price
            position['market_value'] = position['quantity'] * current_price
            position['unrealized_pnl'] = (
                (current_price - position['avg_entry_price']) * position['quantity']
            )

    def _should_take_snapshot(self) -> bool:
        """Check if it's time to take a portfolio snapshot."""
        if not self.last_snapshot_time:
            return True

        time_since_last = datetime.utcnow() - self.last_snapshot_time
        return time_since_last.total_seconds() >= self.snapshot_interval

    def _take_portfolio_snapshot(self) -> None:
        """Take a portfolio snapshot."""
        current_time = datetime.utcnow()
        portfolio_value = self._get_portfolio_value_unlocked()
        position_value = sum(pos['market_value'] for pos in self.current_positions.values())
        total_pnl = self._get_total_pnl_unlocked()

        snapshot = PortfolioSnapshot(
            timestamp=current_time,
            total_value=portfolio_value,
            cash_balance=self.current_cash,
            position_value=position_value,
            unrealized_pnl=total_pnl - self.realized_pnl,
            realized_pnl=self.realized_pnl,
            total_pnl=total_pnl,
            positions_count=len(self.current_positions),
            market_price=self.current_market_data.close if self.current_market_data else Decimal('0')
        )

        self.snapshots.append(snapshot)
        self.last_snapshot_time = current_time

        # Update peak/valley tracking
        if portfolio_value > self.peak_portfolio_value:
            self.peak_portfolio_value = portfolio_value
        elif portfolio_value < self.valley_portfolio_value:
            self.valley_portfolio_value = portfolio_value

        # Update max drawdown
        current_drawdown = self.peak_portfolio_value - portfolio_value
        if current_drawdown > self.max_drawdown:
            self.max_drawdown = current_drawdown
            self.max_drawdown_pct = current_drawdown / self.peak_portfolio_value

    def _check_portfolio_events(self) -> None:
        """Check for significant portfolio events."""
        if not self.callbacks:
            return

        portfolio_value = self._get_portfolio_value_unlocked()
        total_pnl = self._get_total_pnl_unlocked()

        # Check for significant losses
        loss_pct = total_pnl / self.initial_capital
        if loss_pct <= -0.05:  # 5% loss
            self.callbacks.on_significant_loss(float(loss_pct * 100), float(total_pnl))

        # Check for significant gains
        if loss_pct >= 0.10:  # 10% gain
            self.callbacks.on_significant_gain(float(loss_pct * 100), float(total_pnl))

        # Check for new portfolio highs
        if portfolio_value > self.peak_portfolio_value * Decimal('1.02'):  # 2% new high
            self.callbacks.on_portfolio_new_high(float(portfolio_value))

    def _calculate_performance_metrics(self) -> PerformanceMetrics:
        """Calculate comprehensive performance metrics."""
        if len(self.snapshots) < 2:
            # Return zero metrics if insufficient data
            return PerformanceMetrics(
                total_return=Decimal('0'),
                total_return_pct=Decimal('0'),
                annualized_return=Decimal('0'),
                volatility=Decimal('0'),
                sharpe_ratio=Decimal('0'),
                max_drawdown=Decimal('0'),
                max_drawdown_pct=Decimal('0'),
                calmar_ratio=Decimal('0'),
                win_rate=0.0,
                profit_factor=Decimal('0'),
                average_win=Decimal('0'),
                average_loss=Decimal('0')
            )

        # Calculate returns
        current_value = self._get_portfolio_value_unlocked()
        total_return = current_value - self.initial_capital
        total_return_pct = total_return / self.initial_capital

        # Calculate volatility from snapshots
        returns = []
        prev_value = self.initial_capital
        for snapshot in self.snapshots:
            if prev_value > 0:
                period_return = (snapshot.total_value - prev_value) / prev_value
                returns.append(float(period_return))
            prev_value = snapshot.total_value

        volatility = Decimal(str(statistics.stdev(returns))) if len(returns) > 1 else Decimal('0')

        # Calculate Sharpe ratio (assuming 0% risk-free rate)
        avg_return = Decimal(str(statistics.mean(returns))) if returns else Decimal('0')
        sharpe_ratio = avg_return / volatility if volatility > 0 else Decimal('0')

        # Calculate annualized return
        if len(self.snapshots) > 0:
            time_period = (self.snapshots[-1].timestamp - self.snapshots[0].timestamp).total_seconds()
            years = time_period / (365.25 * 24 * 3600)
            if years > 0:
                # Convert Decimal to float for power operation
                ratio = float(current_value / self.initial_capital)
                annualized_return = (ratio ** (1 / years)) - 1
                annualized_return = Decimal(str(annualized_return))
            else:
                annualized_return = Decimal('0')
        else:
            annualized_return = Decimal('0')

        # Calmar ratio
        calmar_ratio = (
            annualized_return / self.max_drawdown_pct
            if self.max_drawdown_pct > 0 else Decimal('0')
        )

        # Trade-based metrics
        winning_pnl = sum(
            trade['realized_pnl'] for trade in self.trade_history
            if trade['realized_pnl'] > 0
        )
        losing_pnl = sum(
            abs(trade['realized_pnl']) for trade in self.trade_history
            if trade['realized_pnl'] < 0
        )

        profit_factor = winning_pnl / losing_pnl if losing_pnl > 0 else Decimal('0')
        win_rate = self.winning_trades / max(self.total_trades, 1)
        average_win = winning_pnl / max(self.winning_trades, 1) if self.winning_trades > 0 else Decimal('0')
        average_loss = losing_pnl / max(self.losing_trades, 1) if self.losing_trades > 0 else Decimal('0')

        return PerformanceMetrics(
            total_return=total_return,
            total_return_pct=total_return_pct,
            annualized_return=annualized_return,
            volatility=volatility,
            sharpe_ratio=sharpe_ratio,
            max_drawdown=self.max_drawdown,
            max_drawdown_pct=self.max_drawdown_pct,
            calmar_ratio=calmar_ratio,
            win_rate=win_rate,
            profit_factor=profit_factor,
            average_win=average_win,
            average_loss=average_loss
        )

    def get_final_summary(self) -> Dict[str, Any]:
        """Get final session summary."""
        # Get data without nested locks
        current_summary = self.get_current_summary()
        performance_analysis = self.get_performance_analysis()

        with self.lock:

            return {
                **current_summary,
                'final_performance': performance_analysis,
                'trade_history': [
                    {
                        'symbol': trade['symbol'],
                        'quantity': trade['quantity'],
                        'entry_price': float(trade['entry_price']),
                        'exit_price': float(trade['exit_price']),
                        'realized_pnl': float(trade['realized_pnl']),
                        'holding_period_hours': trade['holding_period_seconds'] / 3600,
                        'exit_reason': trade['exit_reason']
                    }
                    for trade in self.trade_history
                ]
            }

    def export_data(self) -> Dict[str, Any]:
        """Export all tracker data."""
        final_summary = self.get_final_summary()
        open_positions = self.get_open_positions()

        with self.lock:
            return {
                'session_info': {
                    'session_id': self.session_id,
                    'initial_capital': float(self.initial_capital),
                    'start_time': self.snapshots[0].timestamp.isoformat() if self.snapshots else None,
                    'end_time': self.snapshots[-1].timestamp.isoformat() if self.snapshots else None
                },
                'final_summary': final_summary,
                'snapshots': [snapshot.to_dict() for snapshot in self.snapshots],
                'trade_history': self.trade_history,
                'open_positions': open_positions
            }

    def _get_portfolio_value_unlocked(self) -> Decimal:
        """Get portfolio value without acquiring lock (internal use)."""
        position_value = sum(
            pos['market_value'] for pos in self.current_positions.values()
        )
        return self.current_cash + position_value

    def _get_total_pnl_unlocked(self) -> Decimal:
        """Get total P&L without acquiring lock (internal use)."""
        unrealized_pnl = sum(
            pos['unrealized_pnl'] for pos in self.current_positions.values()
        )
        return self.realized_pnl + unrealized_pnl