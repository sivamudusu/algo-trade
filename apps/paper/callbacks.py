"""
Paper Trading Callbacks - Event Handling and Notifications.

This module provides callback interfaces and implementations for handling
various events during paper trading sessions including order events,
portfolio events, and system events.

Key Features:
- Event callback interface
- Logging callbacks
- Notification callbacks
- Performance monitoring callbacks
- Error handling callbacks

Design Principles:
- Observer pattern: Decouple event generation from handling
- Extensible: Easy to add new callback types
- Non-blocking: Callbacks should not block trading execution
- Error safe: Callback errors should not crash trading
"""

import logging
from datetime import datetime
from typing import Dict, List, Optional, Any, Callable
from abc import ABC, abstractmethod
from decimal import Decimal

from core.models.market_data import MarketData

logger = logging.getLogger(__name__)


class BasePaperTradingCallback(ABC):
    """
    Abstract base class for paper trading callbacks.

    Defines the interface for all paper trading event callbacks.
    """

    @abstractmethod
    def on_session_started(self, session_id: str, session_info: Dict[str, Any]) -> None:
        """
        Called when trading session starts.

        Args:
            session_id: Session identifier
            session_info: Session information
        """
        pass

    @abstractmethod
    def on_session_ended(self, session_id: str, session_summary: Dict[str, Any]) -> None:
        """
        Called when trading session ends.

        Args:
            session_id: Session identifier
            session_summary: Final session summary
        """
        pass

    @abstractmethod
    def on_session_paused(self, session_id: str) -> None:
        """
        Called when trading session is paused.

        Args:
            session_id: Session identifier
        """
        pass

    @abstractmethod
    def on_session_resumed(self, session_id: str) -> None:
        """
        Called when trading session is resumed.

        Args:
            session_id: Session identifier
        """
        pass

    @abstractmethod
    def on_market_data_update(self, market_data: MarketData, portfolio_info: Dict[str, Any]) -> None:
        """
        Called on market data update.

        Args:
            market_data: Latest market data
            portfolio_info: Current portfolio information
        """
        pass

    @abstractmethod
    def on_order_placed(self, order_id: str, order_details: Dict[str, Any]) -> None:
        """
        Called when order is placed.

        Args:
            order_id: Order identifier
            order_details: Order details
        """
        pass

    @abstractmethod
    def on_order_filled(self, order_id: str, fill_details: Dict[str, Any]) -> None:
        """
        Called when order is filled.

        Args:
            order_id: Order identifier
            fill_details: Fill details
        """
        pass

    @abstractmethod
    def on_order_rejected(self, signal: Dict[str, Any], rejection_reason: str) -> None:
        """
        Called when order is rejected.

        Args:
            signal: Original trading signal
            rejection_reason: Reason for rejection
        """
        pass

    @abstractmethod
    def on_position_opened(self, symbol: str, position_info: Dict[str, Any]) -> None:
        """
        Called when position is opened.

        Args:
            symbol: Trading symbol
            position_info: Position information
        """
        pass

    @abstractmethod
    def on_position_closed(self, symbol: str, trade_info: Dict[str, Any]) -> None:
        """
        Called when position is closed.

        Args:
            symbol: Trading symbol
            trade_info: Trade information
        """
        pass

    @abstractmethod
    def on_significant_gain(self, gain_pct: float, total_pnl: float) -> None:
        """
        Called on significant portfolio gains.

        Args:
            gain_pct: Gain percentage
            total_pnl: Total P&L amount
        """
        pass

    @abstractmethod
    def on_significant_loss(self, loss_pct: float, total_pnl: float) -> None:
        """
        Called on significant portfolio losses.

        Args:
            loss_pct: Loss percentage (negative)
            total_pnl: Total P&L amount (negative)
        """
        pass

    @abstractmethod
    def on_portfolio_new_high(self, portfolio_value: float) -> None:
        """
        Called when portfolio reaches new high.

        Args:
            portfolio_value: New high portfolio value
        """
        pass

    @abstractmethod
    def on_error(self, error_type: str, error_message: str) -> None:
        """
        Called when error occurs.

        Args:
            error_type: Type of error
            error_message: Error message
        """
        pass


class LoggingCallback(BasePaperTradingCallback):
    """
    Logging callback implementation.

    Logs all trading events to the configured logger.
    """

    def __init__(self, log_level: str = "INFO"):
        """
        Initialize logging callback.

        Args:
            log_level: Logging level
        """
        self.log_level = log_level
        self.logger = logging.getLogger(f"{__name__}.LoggingCallback")

    def on_session_started(self, session_id: str, session_info: Dict[str, Any]) -> None:
        """Log session start."""
        self.logger.info(f"[{session_id}] Trading session started - "
                        f"Capital: {session_info.get('initial_capital', 0)}")

    def on_session_ended(self, session_id: str, session_summary: Dict[str, Any]) -> None:
        """Log session end."""
        final_value = session_summary.get('final_portfolio_value', 0)
        total_return = session_summary.get('total_return_pct', 0)
        self.logger.info(f"[{session_id}] Trading session ended - "
                        f"Final Value: {final_value}, Return: {total_return:.2f}%")

    def on_session_paused(self, session_id: str) -> None:
        """Log session pause."""
        self.logger.info(f"[{session_id}] Trading session paused")

    def on_session_resumed(self, session_id: str) -> None:
        """Log session resume."""
        self.logger.info(f"[{session_id}] Trading session resumed")

    def on_market_data_update(self, market_data: MarketData, portfolio_info: Dict[str, Any]) -> None:
        """Log market data update."""
        self.logger.debug(f"Market data update: {market_data.symbol} @ {market_data.close}")

    def on_order_placed(self, order_id: str, order_details: Dict[str, Any]) -> None:
        """Log order placement."""
        symbol = order_details.get('symbol', 'Unknown')
        side = order_details.get('side', 'Unknown')
        quantity = order_details.get('quantity', 0)
        price = order_details.get('price', 0)
        self.logger.info(f"Order placed [{order_id}]: {side} {quantity} {symbol} @ {price}")

    def on_order_filled(self, order_id: str, fill_details: Dict[str, Any]) -> None:
        """Log order fill."""
        self.logger.info(f"Order filled [{order_id}]: {fill_details}")

    def on_order_rejected(self, signal: Dict[str, Any], rejection_reason: str) -> None:
        """Log order rejection."""
        symbol = signal.get('symbol', 'Unknown')
        signal_type = signal.get('signal_type', 'Unknown')
        self.logger.warning(f"Order rejected: {signal_type} {symbol} - {rejection_reason}")

    def on_position_opened(self, symbol: str, position_info: Dict[str, Any]) -> None:
        """Log position opening."""
        quantity = position_info.get('quantity', 0)
        price = position_info.get('entry_price', 0)
        self.logger.info(f"Position opened: {quantity} {symbol} @ {price}")

    def on_position_closed(self, symbol: str, trade_info: Dict[str, Any]) -> None:
        """Log position closing."""
        pnl = trade_info.get('realized_pnl', 0)
        exit_reason = trade_info.get('exit_reason', 'Unknown')
        self.logger.info(f"Position closed: {symbol} - P&L: {pnl}, Reason: {exit_reason}")

    def on_significant_gain(self, gain_pct: float, total_pnl: float) -> None:
        """Log significant gains."""
        self.logger.info(f"🎉 Significant gain: {gain_pct:.2f}% (${total_pnl:.2f})")

    def on_significant_loss(self, loss_pct: float, total_pnl: float) -> None:
        """Log significant losses."""
        self.logger.warning(f"⚠️ Significant loss: {loss_pct:.2f}% (${total_pnl:.2f})")

    def on_portfolio_new_high(self, portfolio_value: float) -> None:
        """Log portfolio new high."""
        self.logger.info(f"🚀 Portfolio new high: ${portfolio_value:.2f}")

    def on_error(self, error_type: str, error_message: str) -> None:
        """Log errors."""
        self.logger.error(f"Error [{error_type}]: {error_message}")


class ConsoleCallback(BasePaperTradingCallback):
    """
    Console output callback implementation.

    Prints key trading events to console for real-time monitoring.
    """

    def __init__(self, verbose: bool = False):
        """
        Initialize console callback.

        Args:
            verbose: Whether to print verbose information
        """
        self.verbose = verbose

    def on_session_started(self, session_id: str, session_info: Dict[str, Any]) -> None:
        """Print session start to console."""
        capital = session_info.get('initial_capital', 0)
        symbol = session_info.get('trading_symbol', 'Unknown')
        print(f"\n🚀 Paper Trading Session Started")
        print(f"   Session ID: {session_id}")
        print(f"   Capital: ${capital:,.2f}")
        print(f"   Symbol: {symbol}")
        print(f"   Time: {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S UTC')}")
        print("-" * 50)

    def on_session_ended(self, session_id: str, session_summary: Dict[str, Any]) -> None:
        """Print session end to console."""
        final_value = session_summary.get('final_portfolio_value', 0)
        initial_capital = session_summary.get('initial_capital', 0)
        total_pnl = final_value - initial_capital
        return_pct = (total_pnl / initial_capital * 100) if initial_capital > 0 else 0

        print(f"\n🏁 Paper Trading Session Ended")
        print(f"   Session ID: {session_id}")
        print(f"   Initial Capital: ${initial_capital:,.2f}")
        print(f"   Final Value: ${final_value:,.2f}")
        print(f"   Total P&L: ${total_pnl:,.2f}")
        print(f"   Return: {return_pct:.2f}%")
        print(f"   Duration: {session_summary.get('duration_seconds', 0):.0f} seconds")
        print("=" * 50)

    def on_session_paused(self, session_id: str) -> None:
        """Print session pause to console."""
        print(f"⏸️  Session paused: {session_id}")

    def on_session_resumed(self, session_id: str) -> None:
        """Print session resume to console."""
        print(f"▶️  Session resumed: {session_id}")

    def on_market_data_update(self, market_data: MarketData, portfolio_info: Dict[str, Any]) -> None:
        """Print market data update to console."""
        if self.verbose:
            portfolio_value = portfolio_info.get('portfolio_value', 0)
            current_pnl = portfolio_info.get('current_pnl', 0)
            print(f"📊 {market_data.symbol}: ${market_data.close:.2f} | "
                  f"Portfolio: ${portfolio_value:.2f} | P&L: ${current_pnl:.2f}")

    def on_order_placed(self, order_id: str, order_details: Dict[str, Any]) -> None:
        """Print order placement to console."""
        symbol = order_details.get('symbol', 'Unknown')
        side = order_details.get('side', 'Unknown')
        quantity = order_details.get('quantity', 0)
        price = order_details.get('price', 0)
        print(f"📋 Order Placed: {side} {quantity} {symbol} @ ${price:.2f}")

    def on_order_filled(self, order_id: str, fill_details: Dict[str, Any]) -> None:
        """Print order fill to console."""
        if self.verbose:
            print(f"✅ Order Filled: {order_id}")

    def on_order_rejected(self, signal: Dict[str, Any], rejection_reason: str) -> None:
        """Print order rejection to console."""
        symbol = signal.get('symbol', 'Unknown')
        signal_type = signal.get('signal_type', 'Unknown')
        print(f"❌ Order Rejected: {signal_type} {symbol} - {rejection_reason}")

    def on_position_opened(self, symbol: str, position_info: Dict[str, Any]) -> None:
        """Print position opening to console."""
        quantity = position_info.get('quantity', 0)
        price = position_info.get('entry_price', 0)
        print(f"📈 Position Opened: {quantity} {symbol} @ ${price:.2f}")

    def on_position_closed(self, symbol: str, trade_info: Dict[str, Any]) -> None:
        """Print position closing to console."""
        pnl = trade_info.get('realized_pnl', 0)
        exit_reason = trade_info.get('exit_reason', 'Unknown')
        pnl_symbol = "💰" if pnl > 0 else "📉"
        print(f"{pnl_symbol} Position Closed: {symbol} - P&L: ${pnl:.2f} ({exit_reason})")

    def on_significant_gain(self, gain_pct: float, total_pnl: float) -> None:
        """Print significant gains to console."""
        print(f"\n🎉 SIGNIFICANT GAIN: {gain_pct:.2f}% (${total_pnl:.2f})\n")

    def on_significant_loss(self, loss_pct: float, total_pnl: float) -> None:
        """Print significant losses to console."""
        print(f"\n⚠️  SIGNIFICANT LOSS: {loss_pct:.2f}% (${total_pnl:.2f})\n")

    def on_portfolio_new_high(self, portfolio_value: float) -> None:
        """Print portfolio new high to console."""
        print(f"\n🚀 PORTFOLIO NEW HIGH: ${portfolio_value:,.2f}\n")

    def on_error(self, error_type: str, error_message: str) -> None:
        """Print errors to console."""
        print(f"🚨 ERROR [{error_type}]: {error_message}")


class MetricsCallback(BasePaperTradingCallback):
    """
    Metrics collection callback implementation.

    Collects and stores metrics for analysis and monitoring.
    """

    def __init__(self):
        """Initialize metrics callback."""
        self.session_metrics: Dict[str, Any] = {}
        self.order_metrics: List[Dict[str, Any]] = []
        self.trade_metrics: List[Dict[str, Any]] = []
        self.portfolio_snapshots: List[Dict[str, Any]] = []
        self.error_log: List[Dict[str, Any]] = []

    def on_session_started(self, session_id: str, session_info: Dict[str, Any]) -> None:
        """Record session start metrics."""
        self.session_metrics[session_id] = {
            'start_time': datetime.utcnow(),
            'session_info': session_info,
            'orders_placed': 0,
            'orders_filled': 0,
            'orders_rejected': 0,
            'positions_opened': 0,
            'positions_closed': 0,
            'significant_events': []
        }

    def on_session_ended(self, session_id: str, session_summary: Dict[str, Any]) -> None:
        """Record session end metrics."""
        if session_id in self.session_metrics:
            self.session_metrics[session_id]['end_time'] = datetime.utcnow()
            self.session_metrics[session_id]['session_summary'] = session_summary

    def on_session_paused(self, session_id: str) -> None:
        """Record session pause."""
        pass  # Could track pause/resume times if needed

    def on_session_resumed(self, session_id: str) -> None:
        """Record session resume."""
        pass

    def on_market_data_update(self, market_data: MarketData, portfolio_info: Dict[str, Any]) -> None:
        """Record market data and portfolio state."""
        self.portfolio_snapshots.append({
            'timestamp': datetime.utcnow(),
            'symbol': market_data.symbol,
            'price': float(market_data.close),
            'portfolio_value': portfolio_info.get('portfolio_value', 0),
            'current_pnl': portfolio_info.get('current_pnl', 0)
        })

        # Keep only recent snapshots (last 1000)
        if len(self.portfolio_snapshots) > 1000:
            self.portfolio_snapshots.pop(0)

    def on_order_placed(self, order_id: str, order_details: Dict[str, Any]) -> None:
        """Record order placement metrics."""
        self.order_metrics.append({
            'timestamp': datetime.utcnow(),
            'order_id': order_id,
            'event': 'placed',
            'details': order_details
        })

        # Update session metrics
        for session_metrics in self.session_metrics.values():
            session_metrics['orders_placed'] += 1

    def on_order_filled(self, order_id: str, fill_details: Dict[str, Any]) -> None:
        """Record order fill metrics."""
        self.order_metrics.append({
            'timestamp': datetime.utcnow(),
            'order_id': order_id,
            'event': 'filled',
            'details': fill_details
        })

        # Update session metrics
        for session_metrics in self.session_metrics.values():
            session_metrics['orders_filled'] += 1

    def on_order_rejected(self, signal: Dict[str, Any], rejection_reason: str) -> None:
        """Record order rejection metrics."""
        self.order_metrics.append({
            'timestamp': datetime.utcnow(),
            'event': 'rejected',
            'signal': signal,
            'reason': rejection_reason
        })

        # Update session metrics
        for session_metrics in self.session_metrics.values():
            session_metrics['orders_rejected'] += 1

    def on_position_opened(self, symbol: str, position_info: Dict[str, Any]) -> None:
        """Record position opening metrics."""
        self.trade_metrics.append({
            'timestamp': datetime.utcnow(),
            'symbol': symbol,
            'event': 'opened',
            'details': position_info
        })

        # Update session metrics
        for session_metrics in self.session_metrics.values():
            session_metrics['positions_opened'] += 1

    def on_position_closed(self, symbol: str, trade_info: Dict[str, Any]) -> None:
        """Record position closing metrics."""
        self.trade_metrics.append({
            'timestamp': datetime.utcnow(),
            'symbol': symbol,
            'event': 'closed',
            'details': trade_info
        })

        # Update session metrics
        for session_metrics in self.session_metrics.values():
            session_metrics['positions_closed'] += 1

    def on_significant_gain(self, gain_pct: float, total_pnl: float) -> None:
        """Record significant gain event."""
        event = {
            'timestamp': datetime.utcnow(),
            'type': 'significant_gain',
            'gain_pct': gain_pct,
            'total_pnl': total_pnl
        }

        for session_metrics in self.session_metrics.values():
            session_metrics['significant_events'].append(event)

    def on_significant_loss(self, loss_pct: float, total_pnl: float) -> None:
        """Record significant loss event."""
        event = {
            'timestamp': datetime.utcnow(),
            'type': 'significant_loss',
            'loss_pct': loss_pct,
            'total_pnl': total_pnl
        }

        for session_metrics in self.session_metrics.values():
            session_metrics['significant_events'].append(event)

    def on_portfolio_new_high(self, portfolio_value: float) -> None:
        """Record portfolio new high event."""
        event = {
            'timestamp': datetime.utcnow(),
            'type': 'portfolio_new_high',
            'portfolio_value': portfolio_value
        }

        for session_metrics in self.session_metrics.values():
            session_metrics['significant_events'].append(event)

    def on_error(self, error_type: str, error_message: str) -> None:
        """Record error metrics."""
        self.error_log.append({
            'timestamp': datetime.utcnow(),
            'error_type': error_type,
            'error_message': error_message
        })

    def get_metrics_summary(self) -> Dict[str, Any]:
        """Get comprehensive metrics summary."""
        return {
            'session_metrics': self.session_metrics,
            'total_orders': len(self.order_metrics),
            'total_trades': len(self.trade_metrics),
            'total_errors': len(self.error_log),
            'portfolio_snapshots_count': len(self.portfolio_snapshots)
        }

    def export_metrics(self, file_path: str) -> bool:
        """Export metrics to file."""
        try:
            import json
            metrics_data = {
                'session_metrics': self.session_metrics,
                'order_metrics': self.order_metrics,
                'trade_metrics': self.trade_metrics,
                'portfolio_snapshots': self.portfolio_snapshots,
                'error_log': self.error_log,
                'export_time': datetime.utcnow().isoformat()
            }

            with open(file_path, 'w') as f:
                json.dump(metrics_data, f, indent=2, default=str)

            return True
        except Exception as e:
            logger.error(f"Failed to export metrics: {e}")
            return False


class PaperTradingCallbacks:
    """
    Composite callback manager for paper trading.

    Manages multiple callback implementations and ensures all are called
    for each event without blocking trading execution.
    """

    def __init__(self):
        """Initialize callback manager."""
        self.callbacks: List[BasePaperTradingCallback] = []

        # Add default callbacks
        self.add_callback(LoggingCallback())
        self.add_callback(ConsoleCallback())
        self.add_callback(MetricsCallback())

    def add_callback(self, callback: BasePaperTradingCallback) -> None:
        """
        Add a callback to the manager.

        Args:
            callback: Callback implementation to add
        """
        self.callbacks.append(callback)

    def remove_callback(self, callback: BasePaperTradingCallback) -> None:
        """
        Remove a callback from the manager.

        Args:
            callback: Callback implementation to remove
        """
        if callback in self.callbacks:
            self.callbacks.remove(callback)

    def _call_all_callbacks(self, method_name: str, *args, **kwargs) -> None:
        """
        Call a method on all callbacks safely.

        Args:
            method_name: Method name to call
            *args: Method arguments
            **kwargs: Method keyword arguments
        """
        for callback in self.callbacks:
            try:
                method = getattr(callback, method_name, None)
                if method:
                    method(*args, **kwargs)
            except Exception as e:
                logger.error(f"Callback error in {method_name}: {e}")

    # Event methods - delegate to all callbacks
    def on_session_started(self, session_id: str, session_info: Dict[str, Any]) -> None:
        """Notify all callbacks of session start."""
        self._call_all_callbacks('on_session_started', session_id, session_info)

    def on_session_ended(self, session_id: str, session_summary: Dict[str, Any]) -> None:
        """Notify all callbacks of session end."""
        self._call_all_callbacks('on_session_ended', session_id, session_summary)

    def on_session_paused(self, session_id: str) -> None:
        """Notify all callbacks of session pause."""
        self._call_all_callbacks('on_session_paused', session_id)

    def on_session_resumed(self, session_id: str) -> None:
        """Notify all callbacks of session resume."""
        self._call_all_callbacks('on_session_resumed', session_id)

    def on_market_data_update(self, market_data: MarketData, portfolio_info: Dict[str, Any]) -> None:
        """Notify all callbacks of market data update."""
        self._call_all_callbacks('on_market_data_update', market_data, portfolio_info)

    def on_order_placed(self, order_id: str, order_details: Dict[str, Any]) -> None:
        """Notify all callbacks of order placement."""
        self._call_all_callbacks('on_order_placed', order_id, order_details)

    def on_order_filled(self, order_id: str, fill_details: Dict[str, Any]) -> None:
        """Notify all callbacks of order fill."""
        self._call_all_callbacks('on_order_filled', order_id, fill_details)

    def on_order_rejected(self, signal: Dict[str, Any], rejection_reason: str) -> None:
        """Notify all callbacks of order rejection."""
        self._call_all_callbacks('on_order_rejected', signal, rejection_reason)

    def on_position_opened(self, symbol: str, position_info: Dict[str, Any]) -> None:
        """Notify all callbacks of position opening."""
        self._call_all_callbacks('on_position_opened', symbol, position_info)

    def on_position_closed(self, symbol: str, trade_info: Dict[str, Any]) -> None:
        """Notify all callbacks of position closing."""
        self._call_all_callbacks('on_position_closed', symbol, trade_info)

    def on_significant_gain(self, gain_pct: float, total_pnl: float) -> None:
        """Notify all callbacks of significant gain."""
        self._call_all_callbacks('on_significant_gain', gain_pct, total_pnl)

    def on_significant_loss(self, loss_pct: float, total_pnl: float) -> None:
        """Notify all callbacks of significant loss."""
        self._call_all_callbacks('on_significant_loss', loss_pct, total_pnl)

    def on_portfolio_new_high(self, portfolio_value: float) -> None:
        """Notify all callbacks of portfolio new high."""
        self._call_all_callbacks('on_portfolio_new_high', portfolio_value)

    def on_error(self, error_type: str, error_message: str) -> None:
        """Notify all callbacks of error."""
        self._call_all_callbacks('on_error', error_type, error_message)

    def get_metrics_callback(self) -> Optional[MetricsCallback]:
        """
        Get the metrics callback for data access.

        Returns:
            MetricsCallback: Metrics callback if found
        """
        for callback in self.callbacks:
            if isinstance(callback, MetricsCallback):
                return callback
        return None