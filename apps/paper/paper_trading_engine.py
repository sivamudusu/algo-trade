"""
Paper Trading Engine - Main Orchestrator for Paper Trading.

This module provides the main engine for paper trading that integrates
all components including strategy execution, risk management, order execution,
and portfolio tracking in a realistic simulation environment.

Key Features:
- Complete trading session management
- Real-time market data processing
- Strategy signal execution
- Risk management integration
- Portfolio state tracking
- Performance monitoring

Design Principles:
- Identical to live trading: Same interface and behavior as live trading
- Event-driven: Process market data and trading events in real-time
- Comprehensive logging: Track all trading activity
- State persistence: Maintain state across sessions
"""

import logging
import time
import threading
from datetime import datetime, date, timedelta
import pytz
from decimal import Decimal
from typing import Dict, List, Optional, Any, Callable
from enum import Enum

from core.execution.execution_engine import ExecutionEngine, ExecutionMode
from core.brokers import BrokerFactory, BrokerType
from core.risk import RiskManager
from core.market_data.market_data_service import MarketDataService
from core.strategy.signal_generator import SignalGenerator
from core.models.market_data import MarketData
from .realtime_portfolio_tracker import RealTimePortfolioTracker
from .callbacks import PaperTradingCallbacks

logger = logging.getLogger(__name__)


class TradingSessionState(Enum):
    """Paper trading session state enumeration."""
    INACTIVE = "inactive"
    STARTING = "starting"
    ACTIVE = "active"
    PAUSING = "pausing"
    PAUSED = "paused"
    STOPPING = "stopping"
    STOPPED = "stopped"
    ERROR = "error"


class PaperTradingEngine:
    """
    Main paper trading engine orchestrator.

    Coordinates all aspects of paper trading including strategy execution,
    risk management, order placement, and portfolio tracking.
    """

    def __init__(
        self,
        initial_capital: Decimal = Decimal('100000'),
        trading_symbol: str = "RELIANCE.NS",
        strategy_config: Optional[Dict[str, Any]] = None,
        broker_config: Optional[Dict[str, Any]] = None,
        callbacks: Optional[PaperTradingCallbacks] = None
    ):
        """
        Initialize paper trading engine.

        Args:
            initial_capital: Starting capital for paper trading
            trading_symbol: Symbol to trade
            strategy_config: Strategy configuration
            broker_config: Broker configuration
            callbacks: Event callbacks
        """
        self.initial_capital = initial_capital
        self.trading_symbol = trading_symbol
        self.strategy_config = strategy_config or {}
        self.broker_config = broker_config or {}
        self.callbacks = callbacks or PaperTradingCallbacks()

        # Session state
        self.session_state = TradingSessionState.INACTIVE
        self.session_id = None
        self.session_date = None
        self.session_start_time = None
        self.session_end_time = None

        # Core components
        self.market_data_service = MarketDataService()
        self.risk_manager = RiskManager()
        # SignalGenerator expects TradingConfig, not strategy_config dict
        from core.config.trading_config import TradingConfig
        self.signal_generator = SignalGenerator(TradingConfig())
        self.broker = None
        self.execution_engine = None
        self.portfolio_tracker = None

        # Market data processing
        self.market_data_thread = None
        self.market_data_running = False
        self.last_market_data = None
        self.market_data_interval = 5  # seconds

        # Performance tracking
        self.session_metrics = {
            'start_time': None,
            'end_time': None,
            'duration_seconds': 0,
            'market_data_updates': 0,
            'signals_generated': 0,
            'orders_placed': 0,
            'orders_filled': 0,
            'trades_completed': 0,
            'total_pnl': Decimal('0'),
            'max_drawdown': Decimal('0'),
            'win_rate': 0.0
        }

        # Error handling
        self.last_error = None
        self.error_count = 0

        logger.info(f"PaperTradingEngine initialized for {trading_symbol} with capital {initial_capital}")

    def start_session(self, session_date: Optional[date] = None) -> bool:
        """
        Start a new paper trading session.

        Args:
            session_date: Trading session date (default: today)

        Returns:
            bool: True if session started successfully
        """
        try:
            logger.info("Starting paper trading session...")
            self.session_state = TradingSessionState.STARTING

            # Set session info
            self.session_date = session_date or date.today()
            self.session_start_time = datetime.now(pytz.timezone('Asia/Kolkata'))
            self.session_id = f"PAPER_{self.session_date.strftime('%Y%m%d')}_{self.session_start_time.strftime('%H%M%S')}"

            # Initialize broker
            broker_config = {
                'initial_capital': float(self.initial_capital),
                **self.broker_config
            }
            self.broker = BrokerFactory.create_broker(BrokerType.PAPER, broker_config)

            if not self.broker.connect():
                raise RuntimeError("Failed to connect to paper broker")

            # Initialize execution engine
            self.execution_engine = ExecutionEngine(
                broker=self.broker,
                risk_manager=self.risk_manager,
                market_data_service=self.market_data_service,
                mode=ExecutionMode.PAPER
            )

            # Start execution engine session
            if not self.execution_engine.start_trading_session(self.session_date, self.initial_capital):
                raise RuntimeError("Failed to start execution engine session")

            # Initialize portfolio tracker
            self.portfolio_tracker = RealTimePortfolioTracker(
                initial_capital=self.initial_capital,
                session_id=self.session_id,
                callbacks=self.callbacks
            )

            # Reset session metrics
            self._reset_session_metrics()

            # Backfill historical data for chart and strategy warmup
            try:
                # Calculate backfill range (e.g., 5 days)
                end_backfill = datetime.now()
                start_backfill = end_backfill - timedelta(days=365)
                
                logger.info(f"Backfilling historical data for {self.trading_symbol}...")
                self.market_data_service.fetch_and_store_historical_data(
                    symbol=self.trading_symbol,
                    start_date=start_backfill,
                    end_date=end_backfill,
                    interval="5m"  # Should match what the frontend/strategy expects (usually 5m or 1m)
                )
            except Exception as e:
                logger.warning(f"Failed to backfill historical data: {e}")

            # Start market data processing
            self._start_market_data_processing()

            # Update session state
            self.session_state = TradingSessionState.ACTIVE
            logger.info(f"Paper trading session started: {self.session_id}")

            # Notify callbacks
            self.callbacks.on_session_started(self.session_id, {
                'initial_capital': float(self.initial_capital),
                'trading_symbol': self.trading_symbol,
                'session_date': self.session_date.isoformat(),
                'start_time': self.session_start_time.isoformat()
            })

            return True

        except Exception as e:
            logger.error(f"Failed to start paper trading session: {e}")
            self.session_state = TradingSessionState.ERROR
            self.last_error = str(e)
            self.callbacks.on_error("session_start_failed", str(e))
            return False

    def stop_session(self) -> Dict[str, Any]:
        """
        Stop the current paper trading session.

        Returns:
            Dict: Session summary and final results
        """
        try:
            logger.info("Stopping paper trading session...")
            self.session_state = TradingSessionState.STOPPING

            # Stop market data processing
            self._stop_market_data_processing()

            # Stop execution engine
            if self.execution_engine:
                final_state = self.execution_engine.stop_trading_session()

            # Get final portfolio state
            if self.portfolio_tracker:
                portfolio_summary = self.portfolio_tracker.get_final_summary()
            else:
                portfolio_summary = {}

            # Update session end time and duration
            self.session_end_time = datetime.now(pytz.timezone('Asia/Kolkata'))
            self.session_metrics['end_time'] = self.session_end_time
            if self.session_start_time:
                self.session_metrics['duration_seconds'] = (
                    self.session_end_time - self.session_start_time
                ).total_seconds()

            # Disconnect broker
            if self.broker:
                self.broker.disconnect()

            # Create session summary
            session_summary = {
                'session_id': self.session_id,
                'session_date': self.session_date.isoformat() if self.session_date else None,
                'start_time': self.session_start_time.isoformat() if self.session_start_time else None,
                'end_time': self.session_end_time.isoformat() if self.session_end_time else None,
                'duration_seconds': self.session_metrics['duration_seconds'],
                'initial_capital': float(self.initial_capital),
                'final_portfolio_value': portfolio_summary.get('total_portfolio_value', 0),
                'total_pnl': portfolio_summary.get('total_pnl', 0),
                'total_return_pct': portfolio_summary.get('total_return_pct', 0),
                'metrics': self.session_metrics,
                'portfolio_summary': portfolio_summary
            }

            # Update session state
            self.session_state = TradingSessionState.STOPPED
            logger.info(f"Paper trading session stopped: {self.session_id}")

            # Notify callbacks
            self.callbacks.on_session_ended(self.session_id, session_summary)

            return session_summary

        except Exception as e:
            logger.error(f"Error stopping paper trading session: {e}")
            self.session_state = TradingSessionState.ERROR
            self.last_error = str(e)
            self.callbacks.on_error("session_stop_failed", str(e))
            return {'error': str(e)}

    def pause_session(self) -> bool:
        """
        Pause the current trading session.

        Returns:
            bool: True if paused successfully
        """
        try:
            if self.session_state != TradingSessionState.ACTIVE:
                logger.warning("Cannot pause session - not currently active")
                return False

            logger.info("Pausing paper trading session...")
            self.session_state = TradingSessionState.PAUSING

            # Stop market data processing
            self._stop_market_data_processing()

            self.session_state = TradingSessionState.PAUSED
            logger.info("Paper trading session paused")

            self.callbacks.on_session_paused(self.session_id)
            return True

        except Exception as e:
            logger.error(f"Error pausing session: {e}")
            self.last_error = str(e)
            self.callbacks.on_error("session_pause_failed", str(e))
            return False

    def resume_session(self) -> bool:
        """
        Resume a paused trading session.

        Returns:
            bool: True if resumed successfully
        """
        try:
            if self.session_state != TradingSessionState.PAUSED:
                logger.warning("Cannot resume session - not currently paused")
                return False

            logger.info("Resuming paper trading session...")

            # Restart market data processing
            self._start_market_data_processing()

            self.session_state = TradingSessionState.ACTIVE
            logger.info("Paper trading session resumed")

            self.callbacks.on_session_resumed(self.session_id)
            return True

        except Exception as e:
            logger.error(f"Error resuming session: {e}")
            self.last_error = str(e)
            self.callbacks.on_error("session_resume_failed", str(e))
            return False

    def _start_market_data_processing(self) -> None:
        """Start market data processing thread."""
        if self.market_data_running:
            return

        self.market_data_running = True
        self.market_data_thread = threading.Thread(
            target=self._market_data_loop,
            name=f"MarketData-{self.session_id}"
        )
        self.market_data_thread.daemon = True
        self.market_data_thread.start()

        logger.info("Market data processing started")

    def _stop_market_data_processing(self) -> None:
        """Stop market data processing thread."""
        if not self.market_data_running:
            return

        self.market_data_running = False

        if self.market_data_thread and self.market_data_thread.is_alive():
            self.market_data_thread.join(timeout=5)

        logger.info("Market data processing stopped")

    def _market_data_loop(self) -> None:
        """Main market data processing loop."""
        logger.info("Market data loop started")

        while self.market_data_running:
            try:
                # Get latest market data
                quote = self.market_data_service.get_current_quote(self.trading_symbol)

                if quote:
                    current_price = quote['price']
                    volume = quote['volume']
                    
                    # Create market data object
                    market_data = MarketData(
                        symbol=self.trading_symbol,
                        timestamp=datetime.now(pytz.timezone('Asia/Kolkata')),
                        open=Decimal(str(current_price)),
                        high=Decimal(str(current_price)),
                        low=Decimal(str(current_price)),
                        close=Decimal(str(current_price)),
                        volume=volume,
                        timeframe="5m"  # Explicitly set timeframe
                    )

                    # Persist market data for API/Frontend access
                    self.market_data_service.save_realtime_tick(market_data)

                    # Process market data update
                    self._process_market_data(market_data)

                    # Update metrics
                    self.session_metrics['market_data_updates'] += 1

                # Wait for next update
                time.sleep(self.market_data_interval)

            except Exception as e:
                logger.error(f"Error in market data loop: {e}")
                self.error_count += 1
                self.callbacks.on_error("market_data_error", str(e))

                # Stop if too many errors
                if self.error_count > 10:
                    logger.error("Too many market data errors, stopping session")
                    self.market_data_running = False
                else:
                    time.sleep(1)  # Brief pause before retry

        logger.info("Market data loop ended")

    def _process_market_data(self, market_data: MarketData) -> None:
        """
        Process market data update.

        Args:
            market_data: Latest market data
        """
        try:
            self.last_market_data = market_data

            # Update execution engine with market data
            if self.execution_engine:
                self.execution_engine.process_market_update(market_data)

            # Update portfolio tracker
            if self.portfolio_tracker:
                self.portfolio_tracker.update_market_data(market_data)

            # Generate trading signal
            signal = self.signal_generator.process_market_data(market_data)

            if signal and signal.get('signal_type') != 'HOLD':
                logger.info(f"Trading signal generated: {signal}")
                self.session_metrics['signals_generated'] += 1

                # Process signal through execution engine
                result = self.execution_engine.process_signal(signal, market_data)

                if result['success']:
                    self.session_metrics['orders_placed'] += 1
                    self.callbacks.on_order_placed(result['order_id'], result['order_details'])
                else:
                    self.callbacks.on_order_rejected(signal, result['reason'])

            # Notify callbacks of market data update
            self.callbacks.on_market_data_update(market_data, {
                'portfolio_value': self.portfolio_tracker.get_portfolio_value() if self.portfolio_tracker else 0,
                'current_pnl': self.portfolio_tracker.get_total_pnl() if self.portfolio_tracker else 0
            })

        except Exception as e:
            logger.error(f"Error processing market data: {e}")
            self.callbacks.on_error("market_data_processing_error", str(e))

    def get_current_status(self) -> Dict[str, Any]:
        """
        Get current trading session status.

        Returns:
            Dict: Current status and metrics
        """
        portfolio_summary = {}
        if self.portfolio_tracker:
            portfolio_summary = self.portfolio_tracker.get_current_summary()

        execution_state = {}
        if self.execution_engine:
            execution_state = self.execution_engine.get_current_state()

        return {
            'session_id': self.session_id,
            'session_state': self.session_state.value,
            'session_date': self.session_date.isoformat() if self.session_date else None,
            'trading_symbol': self.trading_symbol,
            'session_duration_seconds': (
                (datetime.now(pytz.timezone('Asia/Kolkata')) - self.session_start_time).total_seconds()
                if self.session_start_time else 0
            ),
            'last_market_data': {
                'symbol': self.last_market_data.symbol,
                'price': float(self.last_market_data.close),
                'timestamp': self.last_market_data.timestamp.isoformat()
            } if self.last_market_data else None,
            'session_metrics': {
                **self.session_metrics,
                'error_count': self.error_count
            },
            'portfolio_summary': portfolio_summary,
            'execution_state': execution_state,
            'last_error': self.last_error
        }

    def get_performance_summary(self) -> Dict[str, Any]:
        """
        Get comprehensive performance summary.

        Returns:
            Dict: Performance analysis
        """
        if not self.execution_engine or not self.portfolio_tracker:
            return {'error': 'Session not active'}

        return {
            'session_performance': self.execution_engine.get_performance_summary(),
            'portfolio_performance': self.portfolio_tracker.get_performance_analysis(),
            'session_metrics': self.session_metrics
        }

    def _reset_session_metrics(self) -> None:
        """Reset session metrics for new session."""
        self.session_metrics = {
            'start_time': self.session_start_time,
            'end_time': None,
            'duration_seconds': 0,
            'market_data_updates': 0,
            'signals_generated': 0,
            'orders_placed': 0,
            'orders_filled': 0,
            'trades_completed': 0,
            'total_pnl': Decimal('0'),
            'max_drawdown': Decimal('0'),
            'win_rate': 0.0
        }

        self.error_count = 0
        self.last_error = None

    def force_close_positions(self) -> Dict[str, Any]:
        """
        Force close all open positions (emergency stop).

        Returns:
            Dict: Close operations results
        """
        try:
            logger.warning("Force closing all positions")

            if not self.execution_engine or not self.last_market_data:
                return {'error': 'Cannot close positions - session not active'}

            # Get open positions from portfolio tracker
            if self.portfolio_tracker:
                open_positions = self.portfolio_tracker.get_open_positions()
            else:
                open_positions = []

            close_results = []

            for position in open_positions:
                # Create exit signal
                exit_signal = {
                    'signal_type': 'EXIT',
                    'symbol': position['symbol'],
                    'reason': 'force_close',
                    'quantity': position['quantity'],
                    'side': 'SELL' if position['quantity'] > 0 else 'BUY'
                }

                # Process exit signal
                result = self.execution_engine.process_signal(exit_signal, self.last_market_data)
                close_results.append({
                    'symbol': position['symbol'],
                    'quantity': position['quantity'],
                    'result': result
                })

            logger.info(f"Force close attempted for {len(open_positions)} positions")
            return {
                'positions_closed': len(open_positions),
                'results': close_results
            }

        except Exception as e:
            logger.error(f"Error force closing positions: {e}")
            return {'error': str(e)}

    def export_session_data(self, file_path: str) -> bool:
        """
        Export complete session data to file.

        Args:
            file_path: Path to export file

        Returns:
            bool: True if export successful
        """
        try:
            session_data = {
                'session_info': {
                    'session_id': self.session_id,
                    'session_date': self.session_date.isoformat() if self.session_date else None,
                    'trading_symbol': self.trading_symbol,
                    'initial_capital': float(self.initial_capital)
                },
                'current_status': self.get_current_status(),
                'performance_summary': self.get_performance_summary()
            }

            # Add execution engine data if available
            if self.execution_engine:
                session_data['execution_data'] = self.execution_engine.state.get_final_session_state()

            # Add portfolio tracker data if available
            if self.portfolio_tracker:
                session_data['portfolio_data'] = self.portfolio_tracker.export_data()

            import json
            with open(file_path, 'w') as f:
                json.dump(session_data, f, indent=2, default=str)

            logger.info(f"Session data exported to: {file_path}")
            return True

        except Exception as e:
            logger.error(f"Failed to export session data: {e}")
            return False