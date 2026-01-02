"""
Tests for Paper Trading Components.

Comprehensive test suite for paper trading functionality including
real-time portfolio tracking, callbacks, and session management.
"""

import pytest
from datetime import datetime, date, timedelta
from decimal import Decimal
from unittest.mock import Mock, patch, MagicMock
import threading
import time

from apps.paper.paper_trading_engine import PaperTradingEngine, TradingSessionState
from apps.paper.realtime_portfolio_tracker import RealTimePortfolioTracker, PortfolioSnapshot
from apps.paper.callbacks import (
    PaperTradingCallbacks, LoggingCallback, ConsoleCallback, MetricsCallback
)
from apps.paper.paper_trading_session import PaperTradingSession
from core.models.market_data import MarketData


class TestRealTimePortfolioTracker:
    """Test suite for RealTimePortfolioTracker."""

    @pytest.fixture
    def portfolio_tracker(self):
        """Create portfolio tracker instance."""
        return RealTimePortfolioTracker(
            initial_capital=Decimal('100000'),
            session_id="TEST_SESSION_123",
            snapshot_interval_seconds=1
        )

    def test_initialization(self, portfolio_tracker):
        """Test portfolio tracker initialization."""
        assert portfolio_tracker.initial_capital == Decimal('100000')
        assert portfolio_tracker.session_id == "TEST_SESSION_123"
        assert portfolio_tracker.current_cash == Decimal('100000')
        assert len(portfolio_tracker.current_positions) == 0

    def test_add_position(self, portfolio_tracker):
        """Test adding a position."""
        portfolio_tracker.add_position(
            symbol="RELIANCE.NS",
            quantity=100,
            entry_price=Decimal('2500.00'),
            entry_time=datetime.utcnow(),
            trade_id="TRADE_123"
        )

        assert "RELIANCE.NS" in portfolio_tracker.current_positions
        position = portfolio_tracker.current_positions["RELIANCE.NS"]
        assert position['quantity'] == 100
        assert position['avg_entry_price'] == Decimal('2500.00')

    def test_close_position(self, portfolio_tracker):
        """Test closing a position."""
        # Add position first
        entry_time = datetime.utcnow()
        portfolio_tracker.add_position(
            symbol="RELIANCE.NS",
            quantity=100,
            entry_price=Decimal('2500.00'),
            entry_time=entry_time,
            trade_id="TRADE_123"
        )

        # Close position
        exit_time = datetime.utcnow()
        pnl = portfolio_tracker.close_position(
            symbol="RELIANCE.NS",
            quantity=100,
            exit_price=Decimal('2600.00'),
            exit_time=exit_time,
            trade_id="TRADE_456"
        )

        assert pnl == Decimal('10000.00')  # (2600 - 2500) * 100
        assert "RELIANCE.NS" not in portfolio_tracker.current_positions
        assert len(portfolio_tracker.trade_history) == 1

    def test_update_market_data(self, portfolio_tracker):
        """Test market data updates."""
        # Add a position
        portfolio_tracker.add_position(
            symbol="RELIANCE.NS",
            quantity=100,
            entry_price=Decimal('2500.00'),
            entry_time=datetime.utcnow(),
            trade_id="TRADE_123"
        )

        # Create market data
        market_data = MarketData(
            symbol="RELIANCE.NS",
            timestamp=datetime.utcnow(),
            open=Decimal('2520'),
            high=Decimal('2550'),
            low=Decimal('2480'),
            close=Decimal('2530'),
            volume=1000
        )

        portfolio_tracker.update_market_data(market_data)

        position = portfolio_tracker.current_positions["RELIANCE.NS"]
        assert position['current_price'] == Decimal('2530')
        assert position['unrealized_pnl'] == Decimal('3000')  # (2530 - 2500) * 100

    def test_portfolio_value_calculation(self, portfolio_tracker):
        """Test portfolio value calculation."""
        initial_value = portfolio_tracker.get_portfolio_value()
        assert initial_value == Decimal('100000')

        # Add a position
        portfolio_tracker.add_position(
            symbol="RELIANCE.NS",
            quantity=100,
            entry_price=Decimal('2500.00'),
            entry_time=datetime.utcnow(),
            trade_id="TRADE_123"
        )

        # Update market price
        market_data = MarketData(
            symbol="RELIANCE.NS",
            timestamp=datetime.utcnow(),
            open=Decimal('2520'),
            high=Decimal('2550'),
            low=Decimal('2480'),
            close=Decimal('2530'),
            volume=1000
        )
        portfolio_tracker.update_market_data(market_data)

        # Portfolio value should be cash + position value
        expected_cash = Decimal('100000') - Decimal('250000')  # Cash after buying
        expected_position_value = Decimal('253000')  # 100 * 2530
        expected_total = expected_cash + expected_position_value

        assert portfolio_tracker.get_portfolio_value() == expected_total

    def test_portfolio_snapshots(self, portfolio_tracker):
        """Test portfolio snapshot creation."""
        # Force snapshot creation by updating market data
        market_data = MarketData(
            symbol="TEST.NS",
            timestamp=datetime.utcnow(),
            open=Decimal('100'),
            high=Decimal('100'),
            low=Decimal('100'),
            close=Decimal('100'),
            volume=1000
        )

        portfolio_tracker.update_market_data(market_data)

        # Wait for snapshot interval
        time.sleep(1.1)

        portfolio_tracker.update_market_data(market_data)

        assert len(portfolio_tracker.snapshots) > 0

    def test_performance_metrics(self, portfolio_tracker):
        """Test performance metrics calculation."""
        # Add some trades
        portfolio_tracker.add_position(
            symbol="RELIANCE.NS",
            quantity=100,
            entry_price=Decimal('2500.00'),
            entry_time=datetime.utcnow(),
            trade_id="TRADE_123"
        )

        # Close with profit
        portfolio_tracker.close_position(
            symbol="RELIANCE.NS",
            quantity=100,
            exit_price=Decimal('2600.00'),
            exit_time=datetime.utcnow(),
            trade_id="TRADE_456"
        )

        performance = portfolio_tracker.get_performance_analysis()
        assert 'metrics' in performance
        assert performance['trade_history_count'] == 1

    def test_current_summary(self, portfolio_tracker):
        """Test current portfolio summary."""
        summary = portfolio_tracker.get_current_summary()

        assert summary['session_id'] == "TEST_SESSION_123"
        assert summary['initial_capital'] == 100000.0
        assert summary['total_portfolio_value'] == 100000.0
        assert 'timestamp' in summary

    def test_thread_safety(self, portfolio_tracker):
        """Test thread safety of portfolio tracker."""
        def add_positions(thread_id):
            for i in range(10):
                portfolio_tracker.add_position(
                    symbol=f"STOCK_{thread_id}_{i}.NS",
                    quantity=10,
                    entry_price=Decimal('1000.00'),
                    entry_time=datetime.utcnow(),
                    trade_id=f"TRADE_{thread_id}_{i}"
                )

        threads = [threading.Thread(target=add_positions, args=(t,)) for t in range(3)]

        for thread in threads:
            thread.start()

        for thread in threads:
            thread.join()

        # Should have 30 positions
        assert len(portfolio_tracker.current_positions) == 30


class TestPaperTradingCallbacks:
    """Test suite for PaperTradingCallbacks."""

    @pytest.fixture
    def callbacks(self):
        """Create callbacks instance."""
        return PaperTradingCallbacks()

    def test_callback_composition(self, callbacks):
        """Test callback composition."""
        assert len(callbacks.callbacks) >= 3  # Default callbacks

        # Add custom callback
        custom_callback = Mock()
        callbacks.add_callback(custom_callback)

        assert custom_callback in callbacks.callbacks

    def test_session_events(self, callbacks):
        """Test session event callbacks."""
        session_info = {
            'initial_capital': 100000,
            'trading_symbol': 'RELIANCE.NS'
        }

        # Should not raise exceptions
        callbacks.on_session_started("SESSION_123", session_info)
        callbacks.on_session_paused("SESSION_123")
        callbacks.on_session_resumed("SESSION_123")

        session_summary = {'final_portfolio_value': 105000}
        callbacks.on_session_ended("SESSION_123", session_summary)

    def test_trading_events(self, callbacks):
        """Test trading event callbacks."""
        market_data = MarketData(
            symbol="RELIANCE.NS",
            timestamp=datetime.utcnow(),
            open=Decimal('2500'),
            high=Decimal('2500'),
            low=Decimal('2500'),
            close=Decimal('2500'),
            volume=1000
        )

        portfolio_info = {'portfolio_value': 100000, 'current_pnl': 0}

        # Should not raise exceptions
        callbacks.on_market_data_update(market_data, portfolio_info)

        order_details = {
            'symbol': 'RELIANCE.NS',
            'side': 'BUY',
            'quantity': 100,
            'price': 2500.0
        }
        callbacks.on_order_placed("ORDER_123", order_details)

        signal = {'signal_type': 'ENTRY_LONG', 'symbol': 'RELIANCE.NS'}
        callbacks.on_order_rejected(signal, "Insufficient funds")

    def test_position_events(self, callbacks):
        """Test position event callbacks."""
        position_info = {
            'quantity': 100,
            'entry_price': 2500.0,
            'trade_id': 'TRADE_123'
        }
        callbacks.on_position_opened("RELIANCE.NS", position_info)

        trade_info = {
            'realized_pnl': 5000.0,
            'exit_reason': 'target_hit'
        }
        callbacks.on_position_closed("RELIANCE.NS", trade_info)

    def test_portfolio_events(self, callbacks):
        """Test portfolio event callbacks."""
        # Should not raise exceptions
        callbacks.on_significant_gain(10.0, 10000.0)
        callbacks.on_significant_loss(-5.0, -5000.0)
        callbacks.on_portfolio_new_high(110000.0)

    def test_error_handling(self, callbacks):
        """Test error event callbacks."""
        callbacks.on_error("connection_error", "Connection lost")

    def test_callback_error_isolation(self, callbacks):
        """Test that callback errors don't propagate."""
        # Add a callback that raises an exception
        bad_callback = Mock()
        bad_callback.on_session_started.side_effect = Exception("Test error")
        callbacks.add_callback(bad_callback)

        # Should not raise exception despite bad callback
        callbacks.on_session_started("SESSION_123", {})


class TestMetricsCallback:
    """Test suite for MetricsCallback."""

    @pytest.fixture
    def metrics_callback(self):
        """Create metrics callback instance."""
        return MetricsCallback()

    def test_session_metrics_tracking(self, metrics_callback):
        """Test session metrics tracking."""
        session_info = {'initial_capital': 100000}
        metrics_callback.on_session_started("SESSION_123", session_info)

        assert "SESSION_123" in metrics_callback.session_metrics
        assert metrics_callback.session_metrics["SESSION_123"]['orders_placed'] == 0

        # Track some events
        order_details = {'symbol': 'RELIANCE.NS', 'quantity': 100}
        metrics_callback.on_order_placed("ORDER_123", order_details)

        assert metrics_callback.session_metrics["SESSION_123"]['orders_placed'] == 1

    def test_order_metrics_tracking(self, metrics_callback):
        """Test order metrics tracking."""
        order_details = {'symbol': 'RELIANCE.NS', 'quantity': 100}
        metrics_callback.on_order_placed("ORDER_123", order_details)

        assert len(metrics_callback.order_metrics) == 1
        assert metrics_callback.order_metrics[0]['order_id'] == "ORDER_123"

    def test_trade_metrics_tracking(self, metrics_callback):
        """Test trade metrics tracking."""
        position_info = {'quantity': 100, 'entry_price': 2500.0}
        metrics_callback.on_position_opened("RELIANCE.NS", position_info)

        trade_info = {'realized_pnl': 5000.0}
        metrics_callback.on_position_closed("RELIANCE.NS", trade_info)

        assert len(metrics_callback.trade_metrics) == 2  # open + close

    def test_portfolio_snapshots_tracking(self, metrics_callback):
        """Test portfolio snapshots tracking."""
        market_data = MarketData(
            symbol="RELIANCE.NS",
            timestamp=datetime.utcnow(),
            open=Decimal('2500'),
            high=Decimal('2500'),
            low=Decimal('2500'),
            close=Decimal('2500'),
            volume=1000
        )

        portfolio_info = {'portfolio_value': 100000, 'current_pnl': 0}

        # Add multiple snapshots
        for i in range(5):
            metrics_callback.on_market_data_update(market_data, portfolio_info)

        assert len(metrics_callback.portfolio_snapshots) == 5

    def test_error_logging(self, metrics_callback):
        """Test error logging."""
        metrics_callback.on_error("test_error", "Test error message")

        assert len(metrics_callback.error_log) == 1
        assert metrics_callback.error_log[0]['error_type'] == "test_error"

    def test_metrics_summary(self, metrics_callback):
        """Test metrics summary generation."""
        # Add some data
        metrics_callback.on_session_started("SESSION_123", {})
        metrics_callback.on_order_placed("ORDER_123", {})
        metrics_callback.on_position_opened("RELIANCE.NS", {})

        summary = metrics_callback.get_metrics_summary()

        assert 'session_metrics' in summary
        assert 'total_orders' in summary
        assert 'total_trades' in summary

    def test_metrics_export(self, metrics_callback, tmp_path):
        """Test metrics export to file."""
        # Add some data
        metrics_callback.on_session_started("SESSION_123", {})
        metrics_callback.on_order_placed("ORDER_123", {})

        # Export to temporary file
        export_file = tmp_path / "test_metrics.json"
        result = metrics_callback.export_metrics(str(export_file))

        assert result is True
        assert export_file.exists()

        # Check file content
        import json
        with open(export_file) as f:
            data = json.load(f)

        assert 'session_metrics' in data
        assert 'order_metrics' in data


class TestPaperTradingSession:
    """Test suite for PaperTradingSession."""

    @pytest.fixture
    def paper_session(self):
        """Create paper trading session instance."""
        return PaperTradingSession(
            symbol="RELIANCE.NS",
            initial_capital=100000,
            session_name="TEST_SESSION"
        )

    def test_initialization(self, paper_session):
        """Test session initialization."""
        assert paper_session.symbol == "RELIANCE.NS"
        assert paper_session.initial_capital == Decimal('100000')
        assert paper_session.session_name == "TEST_SESSION"
        assert paper_session.is_running is False

    @patch('apps.paper.paper_trading_session.PaperTradingEngine')
    def test_session_start(self, mock_engine_class, paper_session):
        """Test session start."""
        # Mock engine
        mock_engine = Mock()
        mock_engine.start_session.return_value = True
        mock_engine_class.return_value = mock_engine

        result = paper_session.start(duration_minutes=5)

        assert result is True
        assert paper_session.is_running is True
        mock_engine.start_session.assert_called_once()
        
        # Cleanup
        paper_session.stop()

    def test_session_stop(self, paper_session):
        """Test session stop."""
        # Mock engine
        paper_session.engine = Mock()
        paper_session.engine = Mock()
        paper_session.engine.stop_session.return_value = {'status': 'completed'}
        paper_session.is_running = True

        result = paper_session.stop()

        assert result['status'] == 'completed'
        assert paper_session.is_running is False

    def test_get_status(self, paper_session):
        """Test status retrieval."""
        status = paper_session.get_status()

        assert 'session_name' in status
        assert 'is_running' in status
        assert status['session_name'] == "TEST_SESSION"

    def test_context_manager(self, paper_session):
        """Test context manager functionality."""
        paper_session.engine = Mock()
        paper_session.engine.stop_trading_session.return_value = {}

        with paper_session as session:
            session.is_running = True  # Simulate running session

        # Should automatically stop
        assert session.is_running is False

    def test_quick_test_session_creation(self):
        """Test quick test session creation."""
        with patch.object(PaperTradingSession, 'start', return_value=True):
            session = PaperTradingSession.create_quick_test_session(duration_minutes=1)
            assert session is not None

    def test_demo_session_creation(self):
        """Test demo session creation."""
        session = PaperTradingSession.create_demo_session()
        assert session.initial_capital == Decimal('100000')


@pytest.mark.integration
class TestPaperTradingIntegration:
    """Integration tests for paper trading components."""

    def test_portfolio_tracker_with_callbacks(self):
        """Test portfolio tracker integration with callbacks."""
        callbacks = PaperTradingCallbacks()
        tracker = RealTimePortfolioTracker(
            initial_capital=Decimal('100000'),
            session_id="INTEGRATION_TEST",
            callbacks=callbacks
        )

        # Add position (should trigger callback)
        tracker.add_position(
            symbol="RELIANCE.NS",
            quantity=100,
            entry_price=Decimal('2500.00'),
            entry_time=datetime.utcnow(),
            trade_id="TRADE_123"
        )

        # Get metrics callback to verify events were recorded
        metrics_callback = callbacks.get_metrics_callback()
        assert metrics_callback is not None
        assert len(metrics_callback.trade_metrics) > 0

    def test_real_time_portfolio_updates(self):
        """Test real-time portfolio updates."""
        tracker = RealTimePortfolioTracker(
            initial_capital=Decimal('100000'),
            session_id="REALTIME_TEST",
            snapshot_interval_seconds=0.1  # Very fast snapshots
        )

        # Add position
        tracker.add_position(
            symbol="RELIANCE.NS",
            quantity=100,
            entry_price=Decimal('2500.00'),
            entry_time=datetime.utcnow(),
            trade_id="TRADE_123"
        )

        # Send multiple market data updates
        for i in range(5):
            price = Decimal(f'{2500 + i * 10}')
            market_data = MarketData(
                symbol="RELIANCE.NS",
                timestamp=datetime.utcnow(),
                open=price,
                high=price,
                low=price,
                close=price,
                volume=1000
            )
            tracker.update_market_data(market_data)
            time.sleep(0.15)  # Wait for snapshot interval

        # Should have multiple snapshots
        assert len(tracker.snapshots) > 1

        # Portfolio value should have changed
        final_value = tracker.get_portfolio_value()
        assert final_value != Decimal('100000')

    def test_paper_trading_session_workflow(self):
        """Test complete paper trading session workflow."""
        session = PaperTradingSession(
            symbol="RELIANCE.NS",
            initial_capital=50000,
            session_name="WORKFLOW_TEST"
        )

        try:
            # Should be able to get status
            initial_status = session.get_status()
            assert initial_status['is_running'] is False

            # Note: We don't actually start the session here as it would require
            # real market data and would be a long-running test

        finally:
            # Ensure session is stopped
            if session.is_running:
                session.stop()


if __name__ == '__main__':
    pytest.main([__file__, '-v'])