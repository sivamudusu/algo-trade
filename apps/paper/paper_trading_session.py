"""
Paper Trading Session - Simplified Session Wrapper.

This module provides a simplified interface for running paper trading sessions
with easy configuration and management.

Key Features:
- Simple session management
- Configuration presets
- Session persistence
- Easy integration with strategies

Design Principles:
- Simplicity: Easy to use interface
- Flexibility: Support multiple configuration options
- Robustness: Handle errors gracefully
- Integration: Work well with existing components
"""

import logging
from datetime import date, datetime
from decimal import Decimal
from typing import Dict, List, Optional, Any
import os

from .paper_trading_engine import PaperTradingEngine
from .callbacks import PaperTradingCallbacks
from core.strategy.signal_generator import SignalGenerator

logger = logging.getLogger(__name__)


class PaperTradingSession:
    """
    Simplified paper trading session wrapper.

    Provides an easy-to-use interface for running paper trading sessions
    with minimal configuration required.
    """

    def __init__(
        self,
        symbol: str = "RELIANCE.NS",
        initial_capital: float = 100000,
        strategy_type: str = "VWAPMeanReversionStrategy",
        session_name: Optional[str] = None
    ):
        """
        Initialize paper trading session.

        Args:
            symbol: Trading symbol
            initial_capital: Starting capital
            strategy_type: Strategy to use
            session_name: Optional session name
        """
        self.symbol = symbol
        self.initial_capital = Decimal(str(initial_capital))
        self.strategy_type = strategy_type
        self.session_name = session_name or f"PaperSession_{symbol}_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}"

        # Session state
        self.engine: Optional[PaperTradingEngine] = None
        self.is_running = False
        self.session_data: Dict[str, Any] = {}
        self._stop_timer = None  # Timer for automatic session stop

        logger.info(f"PaperTradingSession created: {self.session_name}")

    def start(
        self,
        duration_minutes: Optional[int] = None,
        market_data_interval: int = 5,
        custom_config: Optional[Dict[str, Any]] = None
    ) -> bool:
        """
        Start the paper trading session.

        Args:
            duration_minutes: Session duration in minutes (None for manual stop)
            market_data_interval: Market data update interval in seconds
            custom_config: Custom configuration overrides

        Returns:
            bool: True if session started successfully
        """
        try:
            logger.info(f"Starting paper trading session: {self.session_name}")

            # Prepare strategy configuration
            strategy_config = {
                'strategy_type': self.strategy_type,
                **(custom_config.get('strategy', {}) if custom_config else {})
            }
            logger.info(f"Strategy configuration: {strategy_config}")

            # Prepare broker configuration
            broker_config = {
                'initial_capital': float(self.initial_capital),
                'commission_per_order': 20,
                'slippage_buy_pct': 0.0005,
                'slippage_sell_pct': 0.0005,
                **(custom_config.get('broker', {}) if custom_config else {})
            }

            # Create callbacks
            callbacks = PaperTradingCallbacks()

            # Create and configure engine
            self.engine = PaperTradingEngine(
                initial_capital=self.initial_capital,
                trading_symbol=self.symbol,
                strategy_config=strategy_config,
                broker_config=broker_config,
                callbacks=callbacks
            )

            # Set market data interval
            self.engine.market_data_interval = market_data_interval

            # Start the session
            if self.engine.start_session():
                self.is_running = True
                logger.info(f"Paper trading session started successfully: {self.session_name}")

                # Schedule automatic stop if duration specified
                if duration_minutes:
                    import threading
                    self._stop_timer = threading.Timer(
                        duration_minutes * 60,
                        self._auto_stop
                    )
                    self._stop_timer.start()

                return True
            else:
                logger.error(f"Failed to start paper trading session: {self.session_name}")
                return False

        except Exception as e:
            logger.error(f"Error starting paper trading session: {e}")
            return False

    def stop(self) -> Dict[str, Any]:
        """
        Stop the paper trading session.

        Returns:
            Dict: Session summary
        """
        try:
            if not self.is_running or not self.engine:
                logger.warning("Session is not running")
                return {'error': 'Session not running'}

            logger.info(f"Stopping paper trading session: {self.session_name}")

            # Cancel auto-stop timer if it exists
            if self._stop_timer:
                self._stop_timer.cancel()
                self._stop_timer = None

            # Stop the engine
            session_summary = self.engine.stop_session()

            # Update session state
            self.is_running = False
            self.session_data = session_summary

            logger.info(f"Paper trading session stopped: {self.session_name}")
            return session_summary

        except Exception as e:
            logger.error(f"Error stopping paper trading session: {e}")
            return {'error': str(e)}

    def pause(self) -> bool:
        """
        Pause the paper trading session.

        Returns:
            bool: True if paused successfully
        """
        if not self.is_running or not self.engine:
            return False

        return self.engine.pause_session()

    def resume(self) -> bool:
        """
        Resume the paper trading session.

        Returns:
            bool: True if resumed successfully
        """
        if not self.engine:
            return False

        result = self.engine.resume_session()
        if result:
            self.is_running = True
        return result

    def get_status(self) -> Dict[str, Any]:
        """
        Get current session status.

        Returns:
            Dict: Current status information
        """
        if not self.engine:
            return {
                'session_name': self.session_name,
                'is_running': False,
                'status': 'Not started'
            }

        status = self.engine.get_current_status()
        status['session_name'] = self.session_name
        status['is_running'] = self.is_running

        return status

    def get_performance(self) -> Dict[str, Any]:
        """
        Get performance summary.

        Returns:
            Dict: Performance metrics
        """
        if not self.engine:
            return {'error': 'Session not started'}

        return self.engine.get_performance_summary()

    def force_exit_all_positions(self) -> Dict[str, Any]:
        """
        Force exit all open positions.

        Returns:
            Dict: Exit operation results
        """
        if not self.engine:
            return {'error': 'Session not started'}

        return self.engine.force_close_positions()

    def export_session_data(self, directory: str = "paper_trading_sessions") -> str:
        """
        Export session data to file.

        Args:
            directory: Directory to save session data

        Returns:
            str: Path to exported file
        """
        try:
            # Create directory if it doesn't exist
            os.makedirs(directory, exist_ok=True)

            # Generate filename
            timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
            filename = f"{self.session_name}_{timestamp}.json"
            file_path = os.path.join(directory, filename)

            if self.engine and self.engine.export_session_data(file_path):
                logger.info(f"Session data exported to: {file_path}")
                return file_path
            else:
                logger.error("Failed to export session data")
                return ""

        except Exception as e:
            logger.error(f"Error exporting session data: {e}")
            return ""

    def _auto_stop(self) -> None:
        """Automatically stop session (called by timer)."""
        logger.info(f"Auto-stopping session: {self.session_name}")
        self.stop()

    @classmethod
    def create_quick_test_session(
        cls,
        symbol: str = "RELIANCE.NS",
        duration_minutes: int = 5
    ) -> 'PaperTradingSession':
        """
        Create a quick test session with default settings.

        Args:
            symbol: Trading symbol
            duration_minutes: Session duration

        Returns:
            PaperTradingSession: Configured session
        """
        session = cls(
            symbol=symbol,
            initial_capital=50000,  # Smaller capital for testing
            strategy_type="VWAPMeanReversionStrategy",
            session_name=f"QuickTest_{symbol}_{datetime.utcnow().strftime('%H%M%S')}"
        )

        # Start session with short duration
        if session.start(duration_minutes=duration_minutes):
            return session
        else:
            raise RuntimeError("Failed to start quick test session")

    @classmethod
    def create_demo_session(cls, symbol: str = "RELIANCE.NS") -> 'PaperTradingSession':
        """
        Create a demo session for demonstration purposes.

        Args:
            symbol: Trading symbol

        Returns:
            PaperTradingSession: Demo session
        """
        return cls(
            symbol=symbol,
            initial_capital=100000,
            strategy_type="VWAPMeanReversionStrategy",
            session_name=f"Demo_{symbol}_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}"
        )

    @classmethod
    def list_available_strategies(cls) -> List[str]:
        """
        List available trading strategies.

        Returns:
            List[str]: Available strategy names
        """
        # This would be expanded with actual available strategies
        return [
            "VWAPMeanReversionStrategy",
            "SimpleMovingAverageStrategy",
            "RSIStrategy"
        ]

    def __enter__(self):
        """Context manager entry."""
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit - ensure session is stopped."""
        if self.is_running:
            self.stop()


# Convenience functions for quick session management

def run_quick_paper_test(
    symbol: str = "RELIANCE.NS",
    duration_minutes: int = 5,
    initial_capital: float = 50000
) -> Dict[str, Any]:
    """
    Run a quick paper trading test.

    Args:
        symbol: Trading symbol
        duration_minutes: Test duration
        initial_capital: Starting capital

    Returns:
        Dict: Test results
    """
    try:
        with PaperTradingSession(
            symbol=symbol,
            initial_capital=initial_capital,
            session_name=f"QuickTest_{datetime.utcnow().strftime('%H%M%S')}"
        ) as session:

            if session.start(duration_minutes=duration_minutes):
                print(f"Quick test started for {symbol}")
                print("Session will automatically stop after {} minutes".format(duration_minutes))

                # Wait for session to complete
                import time
                time.sleep(duration_minutes * 60 + 5)  # Wait a bit longer

                return session.get_performance()
            else:
                return {'error': 'Failed to start session'}

    except Exception as e:
        logger.error(f"Quick test error: {e}")
        return {'error': str(e)}


def create_paper_trading_demo() -> PaperTradingSession:
    """
    Create a paper trading demo session.

    Returns:
        PaperTradingSession: Demo session ready to start
    """
    return PaperTradingSession.create_demo_session()