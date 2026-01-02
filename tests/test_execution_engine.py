"""
Tests for Execution Engine Components.

Comprehensive test suite covering all execution engine functionality including
order management, portfolio tracking, broker integration, and real-time execution.
"""

import pytest
from datetime import datetime, date, timedelta
from decimal import Decimal
from unittest.mock import Mock, patch, MagicMock
import threading
import time

from core.execution.execution_engine import ExecutionEngine, ExecutionMode
from core.execution.order_manager import OrderManager
from core.execution.portfolio_manager import PortfolioManager
from core.execution.execution_state import ExecutionState, SessionStatus
from core.brokers import BrokerFactory, BrokerType, PaperBroker
from core.models.trading import Order, OrderStatus, OrderType, Side
from core.models.market_data import MarketData
from core.risk import RiskManager
from core.market_data.market_data_service import MarketDataService


class TestOrderManager:
    """Test suite for OrderManager."""

    @pytest.fixture
    def order_manager(self):
        """Create order manager instance."""
        return OrderManager()

    def test_generate_client_order_id(self, order_manager):
        """Test client order ID generation."""
        order_id1 = order_manager.generate_client_order_id()
        order_id2 = order_manager.generate_client_order_id()

        # Should be unique
        assert order_id1 != order_id2

        # Should follow format: ORD_YYYYMMDD_HHMMSS_UUID4
        assert order_id1.startswith("ORD_")
        assert len(order_id1.split("_")) == 4

    def test_register_order(self, order_manager):
        """Test order registration."""
        order = Mock()
        order.client_order_id = "TEST_ORDER_123"

        order_manager.register_order(order)

        assert order.client_order_id in order_manager._orders
        assert order.client_order_id in order_manager._pending_orders
        assert order.client_order_id in order_manager._order_timeouts

    def test_get_order(self, order_manager):
        """Test order retrieval."""
        order = Mock()
        order.client_order_id = "TEST_ORDER_123"

        order_manager.register_order(order)
        retrieved_order = order_manager.get_order("TEST_ORDER_123")

        assert retrieved_order == order

    def test_complete_order(self, order_manager):
        """Test order completion."""
        order = Mock()
        order.client_order_id = "TEST_ORDER_123"
        order.status = OrderStatus.FILLED

        order_manager.register_order(order)
        order_manager.complete_order("TEST_ORDER_123")

        assert "TEST_ORDER_123" not in order_manager._pending_orders
        assert "TEST_ORDER_123" in order_manager._completed_orders

    def test_cancel_order(self, order_manager):
        """Test order cancellation."""
        order = Mock()
        order.client_order_id = "TEST_ORDER_123"
        order.status = OrderStatus.SUBMITTED

        order_manager.register_order(order)
        result = order_manager.cancel_order("TEST_ORDER_123")

        assert result is True
        assert order.status == OrderStatus.CANCELLED

    def test_check_timeouts(self, order_manager):
        """Test order timeout checking."""
        order = Mock()
        order.client_order_id = "TEST_ORDER_123"
        order.status = OrderStatus.SUBMITTED

        # Register with very short timeout
        order_manager.register_order(order, timeout_seconds=0)

        # Wait a bit and check timeouts
        time.sleep(0.1)
        timed_out_orders = order_manager.check_timeouts()

        assert "TEST_ORDER_123" in timed_out_orders
        assert order.status == OrderStatus.CANCELLED

    def test_get_statistics(self, order_manager):
        """Test statistics retrieval."""
        stats = order_manager.get_statistics()

        assert 'total_orders' in stats
        assert 'pending_orders' in stats
        assert 'total_tracked' in stats

    def test_thread_safety(self, order_manager):
        """Test thread safety of order manager."""
        def create_orders(thread_id):
            for i in range(10):
                order = Mock()
                order.client_order_id = f"THREAD_{thread_id}_ORDER_{i}"
                order_manager.register_order(order)

        threads = [threading.Thread(target=create_orders, args=(t,)) for t in range(3)]

        for thread in threads:
            thread.start()

        for thread in threads:
            thread.join()

        # Should have 30 orders total
        assert len(order_manager._orders) == 30


class TestPortfolioManager:
    """Test suite for PortfolioManager."""

    @pytest.fixture
    def portfolio_manager(self):
        """Create portfolio manager instance."""
        manager = PortfolioManager()
        manager.initialize(Decimal('100000'))
        return manager

    def test_initialization(self, portfolio_manager):
        """Test portfolio manager initialization."""
        assert portfolio_manager.cash_balance == Decimal('100000')
        assert portfolio_manager.initial_capital == Decimal('100000')
        assert len(portfolio_manager.positions) == 0

    def test_add_position(self, portfolio_manager):
        """Test adding a position."""
        portfolio_manager.add_position(
            symbol="RELIANCE.NS",
            quantity=100,
            entry_price=Decimal('2500.00'),
            order_id="ORDER_123"
        )

        assert "RELIANCE.NS" in portfolio_manager.positions
        position = portfolio_manager.positions["RELIANCE.NS"]
        assert position.quantity == 100
        assert position.entry_price == Decimal('2500.00')

    def test_reduce_position(self, portfolio_manager):
        """Test reducing a position."""
        # First add a position
        portfolio_manager.add_position(
            symbol="RELIANCE.NS",
            quantity=100,
            entry_price=Decimal('2500.00'),
            order_id="ORDER_123"
        )

        # Then reduce it
        pnl = portfolio_manager.reduce_position(
            symbol="RELIANCE.NS",
            quantity=50,
            exit_price=Decimal('2600.00'),
            order_id="ORDER_456"
        )

        assert pnl == Decimal('5000.00')  # (2600 - 2500) * 50
        position = portfolio_manager.positions["RELIANCE.NS"]
        assert position.quantity == 50

    def test_update_market_prices(self, portfolio_manager):
        """Test market price updates."""
        # Add a position
        portfolio_manager.add_position(
            symbol="RELIANCE.NS",
            quantity=100,
            entry_price=Decimal('2500.00'),
            order_id="ORDER_123"
        )

        # Update market price
        portfolio_manager.update_market_prices({
            "RELIANCE.NS": Decimal('2600.00')
        })

        position = portfolio_manager.positions["RELIANCE.NS"]
        assert position.current_price == Decimal('2600.00')
        assert position.unrealized_pnl == Decimal('10000.00')  # (2600 - 2500) * 100

    def test_get_total_value(self, portfolio_manager):
        """Test total portfolio value calculation."""
        # Add a position
        portfolio_manager.add_position(
            symbol="RELIANCE.NS",
            quantity=100,
            entry_price=Decimal('2500.00'),
            order_id="ORDER_123"
        )

        # Update market price
        portfolio_manager.update_market_prices({
            "RELIANCE.NS": Decimal('2600.00')
        })

        # Cash should be reduced by purchase, position value should be current market value
        expected_cash = Decimal('100000') - (100 * Decimal('2500.00'))  # 75000
        expected_position_value = 100 * Decimal('2600.00')  # 260000
        expected_total = expected_cash + expected_position_value  # 335000

        assert portfolio_manager.get_total_value() == expected_total

    def test_cash_operations(self, portfolio_manager):
        """Test cash deduction and addition."""
        initial_cash = portfolio_manager.cash_balance

        # Deduct cash
        result = portfolio_manager.deduct_cash(Decimal('1000.00'))
        assert result is True
        assert portfolio_manager.cash_balance == initial_cash - Decimal('1000.00')

        # Add cash
        portfolio_manager.add_cash(Decimal('500.00'))
        assert portfolio_manager.cash_balance == initial_cash - Decimal('500.00')

        # Try to deduct more than available
        result = portfolio_manager.deduct_cash(Decimal('200000.00'))
        assert result is False

    def test_portfolio_summary(self, portfolio_manager):
        """Test portfolio summary generation."""
        summary = portfolio_manager.get_portfolio_summary()

        assert 'initial_capital' in summary
        assert 'cash_balance' in summary
        assert 'total_portfolio_value' in summary
        assert 'open_positions' in summary
        assert 'statistics' in summary


class TestExecutionState:
    """Test suite for ExecutionState."""

    @pytest.fixture
    def execution_state(self):
        """Create execution state instance."""
        return ExecutionState()

    def test_initialization(self, execution_state):
        """Test execution state initialization."""
        execution_state.initialize(Decimal('100000'), date.today())

        assert execution_state.initial_capital == Decimal('100000')
        assert execution_state.session_date == date.today()
        assert execution_state.status == SessionStatus.ACTIVE
        assert len(execution_state.portfolio_snapshots) == 1  # Initial snapshot

    def test_order_events(self, execution_state):
        """Test order event recording."""
        execution_state.initialize(Decimal('100000'), date.today())

        order = Mock()
        order.client_order_id = "TEST_ORDER"
        order.symbol = "RELIANCE.NS"
        order.side = Side.BUY
        order.quantity = 100
        order.price = Decimal('2500.00')
        order.order_type = OrderType.MARKET
        order.broker_order_id = "BROKER_123"

        execution_state.record_order_submitted(order)

        assert len(execution_state.order_events) == 1
        assert execution_state.order_events[0].order_id == "TEST_ORDER"

    def test_portfolio_snapshots(self, execution_state):
        """Test portfolio snapshot taking."""
        execution_state.initialize(Decimal('100000'), date.today())

        execution_state.take_portfolio_snapshot(
            cash_balance=Decimal('95000'),
            total_portfolio_value=Decimal('105000'),
            realized_pnl=Decimal('2000'),
            unrealized_pnl=Decimal('3000'),
            total_pnl=Decimal('5000'),
            open_positions_count=1
        )

        assert len(execution_state.portfolio_snapshots) == 2  # Initial + new
        latest_snapshot = execution_state.portfolio_snapshots[-1]
        assert latest_snapshot.total_pnl == Decimal('5000')

    def test_session_summary(self, execution_state):
        """Test session summary generation."""
        execution_state.initialize(Decimal('100000'), date.today())

        summary = execution_state.get_session_summary()

        assert 'session_info' in summary
        assert 'session_metrics' in summary
        assert summary['session_info']['initial_capital'] == 100000.0


class TestPaperBroker:
    """Test suite for PaperBroker."""

    @pytest.fixture
    def paper_broker(self):
        """Create paper broker instance."""
        config = {
            'initial_capital': 100000,
            'commission_per_order': 20,
            'slippage_buy_pct': 0.0005,
            'slippage_sell_pct': 0.0005
        }
        broker = PaperBroker(config)
        broker.connect()
        return broker

    def test_connection(self, paper_broker):
        """Test broker connection."""
        assert paper_broker.is_connected() is True

    def test_account_summary(self, paper_broker):
        """Test account summary retrieval."""
        summary = paper_broker.get_account_summary()

        assert 'cash_balance' in summary
        assert 'total_portfolio_value' in summary
        assert summary['initial_capital'] == 100000.0

    def test_order_placement(self, paper_broker):
        """Test order placement."""
        order_data = {
            'symbol': 'RELIANCE.NS',
            'side': Side.BUY,
            'order_type': OrderType.MARKET,
            'quantity': 10,
            'price': Decimal('2500.00')
        }

        # Mock market data service to return a price
        with patch.object(paper_broker.market_data_service, 'get_current_price', return_value=2500.0):
            with patch.object(paper_broker.market_data_service, 'is_market_open', return_value=True):
                result = paper_broker.place_order(order_data)

        assert result.success is True
        assert result.broker_order_id is not None

    def test_order_validation(self, paper_broker):
        """Test order validation."""
        # Test invalid order
        invalid_order = {
            'symbol': 'RELIANCE.NS',
            'side': Side.BUY,
            # Missing required fields
        }

        is_valid, error_msg = paper_broker.validate_order(invalid_order)
        assert is_valid is False
        assert "quantity" in error_msg

    def test_portfolio_positions(self, paper_broker):
        """Test portfolio position retrieval."""
        positions = paper_broker.get_portfolio_positions()
        assert isinstance(positions, list)

    def test_cash_balance(self, paper_broker):
        """Test cash balance retrieval."""
        balance = paper_broker.get_cash_balance()
        assert balance == Decimal('100000')


class TestExecutionEngine:
    """Test suite for ExecutionEngine."""

    @pytest.fixture
    def execution_engine(self):
        """Create execution engine instance."""
        # Create mock components
        broker = Mock()
        broker.is_connected.return_value = True
        broker.connect.return_value = True

        risk_manager = Mock()
        market_data_service = Mock()

        return ExecutionEngine(
            broker=broker,
            risk_manager=risk_manager,
            market_data_service=market_data_service,
            mode=ExecutionMode.PAPER
        )

    def test_initialization(self, execution_engine):
        """Test execution engine initialization."""
        assert execution_engine.mode == ExecutionMode.PAPER
        assert execution_engine.is_trading_active is False

    def test_start_trading_session(self, execution_engine):
        """Test starting a trading session."""
        result = execution_engine.start_trading_session(
            date.today(),
            Decimal('100000')
        )

        assert result is True
        assert execution_engine.is_trading_active is True

    def test_process_signal_validation(self, execution_engine):
        """Test signal processing validation."""
        # Start session first
        execution_engine.start_trading_session(date.today(), Decimal('100000'))

        # Configure risk manager to not have kill switch active
        execution_engine.risk_manager.kill_switch_active = False

        # Test invalid signal
        invalid_signal = {'invalid': 'signal'}
        market_data = Mock()

        result = execution_engine.process_signal(invalid_signal, market_data)

        assert result['success'] is False
        assert 'Invalid signal structure' in result['reason']

    def test_process_signal_risk_rejection(self, execution_engine):
        """Test signal processing with risk rejection."""
        # Start session
        execution_engine.start_trading_session(date.today(), Decimal('100000'))

        # Configure risk manager to reject
        execution_engine.risk_manager.validate_new_trade.return_value = (
            False, "Risk limit exceeded", {}
        )
        execution_engine.risk_manager.kill_switch_active = False

        # Configure market data service
        execution_engine.market_data_service.is_market_open.return_value = True

        signal = {
            'signal_type': 'ENTRY_LONG',
            'symbol': 'RELIANCE.NS',
            'quantity': 100
        }

        market_data = MarketData(
            symbol='RELIANCE.NS',
            timestamp=datetime.utcnow(),
            open=Decimal('2500'),
            high=Decimal('2500'),
            low=Decimal('2500'),
            close=Decimal('2500'),
            volume=1000
        )

        result = execution_engine.process_signal(signal, market_data)

        assert result['success'] is False
        assert 'Risk rejection' in result['reason']

    def test_market_data_processing(self, execution_engine):
        """Test market data processing."""
        # Start session
        execution_engine.start_trading_session(date.today(), Decimal('100000'))

        market_data = MarketData(
            symbol='RELIANCE.NS',
            timestamp=datetime.utcnow(),
            open=Decimal('2500'),
            high=Decimal('2500'),
            low=Decimal('2500'),
            close=Decimal('2500'),
            volume=1000
        )

        # Should not raise exception
        execution_engine.process_market_update(market_data)

    def test_stop_trading_session(self, execution_engine):
        """Test stopping trading session."""
        # Start session first
        execution_engine.start_trading_session(date.today(), Decimal('100000'))

        result = execution_engine.stop_trading_session()

        assert execution_engine.is_trading_active is False
        assert isinstance(result, dict)

    def test_get_current_state(self, execution_engine):
        """Test current state retrieval."""
        state = execution_engine.get_current_state()

        assert 'is_active' in state
        assert 'mode' in state
        assert 'broker_connected' in state


class TestBrokerFactory:
    """Test suite for BrokerFactory."""

    def test_create_paper_broker(self):
        """Test paper broker creation."""
        broker = BrokerFactory.create_paper_broker(initial_capital=50000)

        assert isinstance(broker, PaperBroker)
        assert broker.initial_capital == Decimal('50000')

    def test_create_broker_with_type(self):
        """Test broker creation with specific type."""
        config = {'initial_capital': 100000}
        broker = BrokerFactory.create_broker(BrokerType.PAPER, config)

        assert isinstance(broker, PaperBroker)

    def test_get_supported_broker_types(self):
        """Test getting supported broker types."""
        types = BrokerFactory.get_supported_broker_types()

        assert 'paper' in types
        assert isinstance(types, list)

    def test_test_brokers_creation(self):
        """Test test brokers creation."""
        test_brokers = BrokerFactory.create_test_brokers()

        assert 'standard' in test_brokers
        assert 'high_capital' in test_brokers
        assert 'high_cost' in test_brokers
        assert 'low_capital' in test_brokers


@pytest.mark.integration
class TestExecutionEngineIntegration:
    """Integration tests for execution engine with real components."""

    @pytest.fixture
    def integrated_engine(self):
        """Create execution engine with real components."""
        # Create paper broker
        broker = BrokerFactory.create_paper_broker(initial_capital=100000)

        # Create risk manager
        risk_manager = RiskManager()

        # Create market data service
        market_data_service = MarketDataService()

        return ExecutionEngine(
            broker=broker,
            risk_manager=risk_manager,
            market_data_service=market_data_service,
            mode=ExecutionMode.PAPER
        )

    def test_full_trading_workflow(self, integrated_engine):
        """Test complete trading workflow."""
        # Start session
        result = integrated_engine.start_trading_session(
            date.today(),
            Decimal('100000')
        )
        assert result is True

        # Create valid market data
        market_data = MarketData(
            symbol='RELIANCE.NS',
            timestamp=datetime.utcnow(),
            open=Decimal('2500'),
            high=Decimal('2520'),
            low=Decimal('2480'),
            close=Decimal('2510'),
            volume=10000
        )

        # Process market data
        integrated_engine.process_market_update(market_data)

        # Create a trading signal
        signal = {
            'signal_type': 'ENTRY_LONG',
            'symbol': 'RELIANCE.NS',
            'quantity': 10,
            'price': Decimal('2510')
        }

        # Process signal (might be rejected due to risk limits, but should not crash)
        result = integrated_engine.process_signal(signal, market_data)
        assert 'success' in result

        # Stop session
        summary = integrated_engine.stop_trading_session()
        assert isinstance(summary, dict)

    def test_portfolio_state_consistency(self, integrated_engine):
        """Test portfolio state consistency throughout trading."""
        # Start session
        integrated_engine.start_trading_session(date.today(), Decimal('100000'))

        # Get initial state
        initial_state = integrated_engine.get_current_state()
        assert initial_state['portfolio_value'] > 0

        # Process some market data
        for i in range(5):
            market_data = MarketData(
                symbol='RELIANCE.NS',
                timestamp=datetime.utcnow(),
                open=Decimal(f'{2500 + i}'),
                high=Decimal(f'{2520 + i}'),
                low=Decimal(f'{2480 + i}'),
                close=Decimal(f'{2510 + i}'),
                volume=1000
            )
            integrated_engine.process_market_update(market_data)

        # State should remain consistent
        current_state = integrated_engine.get_current_state()
        assert current_state['is_active'] is True

        # Stop session
        integrated_engine.stop_trading_session()


if __name__ == '__main__':
    pytest.main([__file__, '-v'])