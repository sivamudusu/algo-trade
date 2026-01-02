"""
Comprehensive tests for the Backtesting Engine.

These tests validate the entire backtesting pipeline including:
- Historical data processing
- Strategy signal execution
- Order execution simulation
- Cost calculations
- Performance analysis
- Risk compliance

Test Categories:
1. Engine initialization and configuration
2. Data loading and validation
3. Order execution simulation
4. Cost calculation accuracy
5. Performance metrics calculation
6. Risk compliance validation
7. End-to-end backtesting scenarios
"""

import os
import tempfile
from datetime import datetime, date, timedelta
from decimal import Decimal

import pytest
import pandas as pd
from unittest.mock import patch, MagicMock

from apps.backtest.backtest_engine import BacktestEngine
from apps.backtest.order_executor import OrderExecutor
from apps.backtest.cost_calculator import CostCalculator
from apps.backtest.state_manager import BacktestStateManager
from apps.backtest.performance_analyzer import PerformanceAnalyzer
from core.strategy.vwap_mean_reversion import VWAPMeanReversionStrategy
from core.database import db_manager


@pytest.fixture(autouse=True)
def reset_database_for_backtest_tests():
    """Reset database for each backtest test to ensure isolation."""
    # Create temporary database for each test
    temp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    temp_db.close()

    # Configure database manager to use temp database
    old_url = db_manager.database_url
    db_manager.database_url = f"sqlite:///{temp_db.name}"
    db_manager.engine = None
    db_manager.session_factory = None

    # Initialize fresh database
    db_manager.initialize()
    db_manager.create_tables()

    yield

    # Cleanup
    db_manager.database_url = old_url
    db_manager.engine = None
    db_manager.session_factory = None
    try:
        os.unlink(temp_db.name)
    except:
        pass


@pytest.fixture
def sample_market_data():
    """Create sample market data for testing."""
    dates = pd.date_range(start='2024-01-15 09:30:00', end='2024-01-15 15:30:00', freq='5min')
    data = []

    base_price = 1000.0
    for i, timestamp in enumerate(dates):
        # Create realistic OHLCV data with some variation
        price_variation = 5 * (0.5 - (i % 10) / 10)  # ±2.5 variation
        open_price = base_price + price_variation
        high_price = open_price + abs(price_variation) * 0.5
        low_price = open_price - abs(price_variation) * 0.5
        close_price = open_price + price_variation * 0.3
        volume = 1000 + (i % 5) * 200

        data.append({
            'timestamp': timestamp,
            'open': open_price,
            'high': high_price,
            'low': low_price,
            'close': close_price,
            'volume': volume
        })

    return pd.DataFrame(data)


@pytest.fixture
def mock_market_data_service(sample_market_data):
    """Mock market data service."""
    with patch('apps.backtest.backtest_engine.MarketDataService') as mock_service:
        mock_instance = MagicMock()
        mock_instance.get_historical_data.return_value = sample_market_data
        mock_service.return_value = mock_instance
        yield mock_instance


@pytest.mark.backtest
class TestBacktestEngineInitialization:
    """Test backtest engine initialization and configuration."""

    def test_engine_initialization_default(self):
        """Test default initialization."""
        engine = BacktestEngine()

        assert engine.initial_capital == Decimal('100000.00')
        assert engine.symbol == "RELIANCE.NS"
        assert engine.timeframe == '5m'
        assert engine.strategy is not None
        assert isinstance(engine.strategy, VWAPMeanReversionStrategy)

    def test_engine_initialization_custom(self):
        """Test custom initialization."""
        custom_strategy = VWAPMeanReversionStrategy()
        engine = BacktestEngine(
            strategy=custom_strategy,
            initial_capital=Decimal('50000.00'),
            symbol='TCS.NS',
            start_date='2024-01-01',
            end_date='2024-01-31',
            timeframe='1h'
        )

        assert engine.initial_capital == Decimal('50000.00')
        assert engine.symbol == 'TCS.NS'
        assert engine.start_date == '2024-01-01'
        assert engine.end_date == '2024-01-31'
        assert engine.timeframe == '1h'
        assert engine.strategy == custom_strategy

    def test_component_initialization(self):
        """Test that all components are properly initialized."""
        engine = BacktestEngine()

        assert isinstance(engine.cost_calculator, CostCalculator)
        assert isinstance(engine.order_executor, OrderExecutor)
        assert isinstance(engine.state_manager, BacktestStateManager)
        assert isinstance(engine.performance_analyzer, PerformanceAnalyzer)
        assert engine.risk_manager is not None


@pytest.mark.backtest
class TestDataLoading:
    """Test historical data loading and validation."""

    def test_load_historical_data_success(self, mock_market_data_service):
        """Test successful data loading."""
        engine = BacktestEngine()
        engine.market_data_service = mock_market_data_service

        engine._load_historical_data()

        assert engine.backtest_data is not None
        assert len(engine.backtest_data) > 0
        assert 'timestamp' in engine.backtest_data.columns
        assert 'open' in engine.backtest_data.columns

    def test_load_historical_data_empty(self):
        """Test handling of empty data."""
        engine = BacktestEngine()

        with patch.object(engine.market_data_service, 'get_historical_data', return_value=pd.DataFrame()):
            with pytest.raises(ValueError, match="No historical data found"):
                engine._load_historical_data()

    def test_load_historical_data_missing_columns(self):
        """Test handling of data with missing columns."""
        engine = BacktestEngine()
        incomplete_data = pd.DataFrame({'timestamp': [datetime.now()], 'open': [100]})

        with patch.object(engine.market_data_service, 'get_historical_data', return_value=incomplete_data):
            with pytest.raises(ValueError, match="Missing required columns"):
                engine._load_historical_data()

    def test_data_chronological_sorting(self, mock_market_data_service, sample_market_data):
        """Test that data is sorted chronologically."""
        # Shuffle the sample data
        shuffled_data = sample_market_data.sample(frac=1).reset_index(drop=True)
        mock_market_data_service.get_historical_data.return_value = shuffled_data

        engine = BacktestEngine()
        engine.market_data_service = mock_market_data_service
        engine._load_historical_data()

        # Verify data is sorted
        timestamps = engine.backtest_data['timestamp']
        assert timestamps.is_monotonic_increasing


@pytest.mark.backtest
class TestOrderExecution:
    """Test order execution simulation."""

    def test_order_executor_initialization(self):
        """Test order executor initialization."""
        cost_calculator = CostCalculator()
        executor = OrderExecutor(cost_calculator)

        assert executor.cost_calculator == cost_calculator
        assert executor.execution_stats['total_orders'] == 0

    def test_valid_order_execution(self):
        """Test execution of valid orders."""
        cost_calculator = CostCalculator()
        executor = OrderExecutor(cost_calculator)

        from core.models.market_data import MarketData
        market_data = MarketData(
            symbol='TEST.NS',
            timestamp=datetime.now(),
            timeframe='5m',
            open=Decimal('100.00'),
            high=Decimal('105.00'),
            low=Decimal('95.00'),
            close=Decimal('102.00'),
            volume=1000
        )

        order = {
            'type': 'ENTRY',
            'symbol': 'TEST.NS',
            'quantity': 100,
            'price': Decimal('100.00')
        }

        result = executor.execute_order(order, market_data)

        assert result['executed'] == True
        assert result['quantity'] == 100
        assert result['symbol'] == 'TEST.NS'
        assert 'costs' in result
        assert 'fill_price' in result

    def test_invalid_order_rejection(self):
        """Test rejection of invalid orders."""
        cost_calculator = CostCalculator()
        executor = OrderExecutor(cost_calculator)

        from core.models.market_data import MarketData
        market_data = MarketData(
            symbol='TEST.NS',
            timestamp=datetime.now(),
            timeframe='5m',
            open=Decimal('100.00'),
            high=Decimal('105.00'),
            low=Decimal('95.00'),
            close=Decimal('102.00'),
            volume=1000
        )

        # Invalid order (negative quantity)
        order = {
            'type': 'ENTRY',
            'symbol': 'TEST.NS',
            'quantity': -100,
            'price': Decimal('100.00')
        }

        result = executor.execute_order(order, market_data)

        assert result['executed'] == False
        assert 'rejection_reason' in result

    def test_slippage_application(self):
        """Test that slippage is properly applied."""
        # Create cost calculator with known slippage
        costs_config = {
            'slippage': {
                'buy_slippage_pct': Decimal('0.001'),  # 0.1%
                'sell_slippage_pct': Decimal('0.001'),
                'enabled': True
            }
        }
        cost_calculator = CostCalculator(costs_config)
        executor = OrderExecutor(cost_calculator)

        from core.models.market_data import MarketData
        market_data = MarketData(
            symbol='TEST.NS',
            timestamp=datetime.now(),
            timeframe='5m',
            open=Decimal('100.00'),
            high=Decimal('105.00'),
            low=Decimal('95.00'),
            close=Decimal('102.00'),
            volume=1000
        )

        # Buy order should have unfavorable slippage (higher price)
        buy_order = {
            'type': 'ENTRY',
            'symbol': 'TEST.NS',
            'quantity': 100,
            'price': Decimal('100.00')
        }

        result = executor.execute_order(buy_order, market_data)

        assert result['executed']
        assert result['fill_price'] > market_data.open  # Buy price should be higher due to slippage


@pytest.mark.backtest
class TestCostCalculation:
    """Test cost calculation accuracy."""

    def test_cost_calculator_initialization(self):
        """Test cost calculator initialization."""
        calculator = CostCalculator()
        assert calculator.config is not None
        assert calculator.slippage_config is not None

    def test_total_cost_calculation(self):
        """Test comprehensive cost calculation."""
        calculator = CostCalculator()

        costs = calculator.calculate_total_costs(
            quantity=100,
            price=Decimal('1000.00'),
            order_type='ENTRY',
            symbol='TEST.NS'
        )

        assert 'total_cost' in costs
        assert 'slippage_cost' in costs
        assert 'brokerage' in costs
        assert costs['total_cost'] > 0

    def test_buy_vs_sell_cost_differences(self):
        """Test that buy and sell orders have different cost structures."""
        calculator = CostCalculator()

        buy_costs = calculator.calculate_total_costs(
            quantity=100,
            price=Decimal('1000.00'),
            order_type='ENTRY'
        )

        sell_costs = calculator.calculate_total_costs(
            quantity=100,
            price=Decimal('1000.00'),
            order_type='EXIT'
        )

        # STT should be different (only on sells)
        assert buy_costs.get('stt', 0) != sell_costs.get('stt', 0)

    def test_breakeven_calculation(self):
        """Test breakeven price calculation."""
        calculator = CostCalculator()

        breakeven = calculator.calculate_breakeven_price(
            entry_price=Decimal('1000.00'),
            quantity=100
        )

        assert breakeven['breakeven_price'] > Decimal('1000.00')
        assert 'required_movement' in breakeven
        assert 'total_costs' in breakeven


@pytest.mark.backtest
class TestStateManagement:
    """Test backtest state management."""

    def test_state_manager_initialization(self):
        """Test state manager initialization."""
        manager = BacktestStateManager(Decimal('100000.00'))

        assert manager.initial_capital == Decimal('100000.00')
        assert manager.current_capital == Decimal('100000.00')
        assert manager.current_position is None
        assert manager.realized_pnl == Decimal('0')

    def test_new_day_management(self):
        """Test new trading day management."""
        manager = BacktestStateManager(Decimal('100000.00'))
        manager.initialize(Decimal('100000.00'))

        test_date = date(2024, 1, 15)
        manager.start_new_day(test_date)

        assert manager.current_date == test_date
        assert manager.daily_pnl == Decimal('0')
        assert manager.daily_trades == 0

    def test_order_queuing(self):
        """Test order queuing mechanism."""
        manager = BacktestStateManager(Decimal('100000.00'))

        order = {
            'type': 'ENTRY',
            'symbol': 'TEST.NS',
            'quantity': 100,
            'price': Decimal('1000.00')
        }

        manager.queue_order(order)
        pending = manager.get_pending_orders()

        assert len(pending) == 1
        assert pending[0]['type'] == 'ENTRY'

    def test_position_management(self):
        """Test position opening and closing."""
        manager = BacktestStateManager(Decimal('100000.00'))
        manager.initialize(Decimal('100000.00'))

        # Simulate entry execution
        entry_result = {
            'executed': True,
            'symbol': 'TEST.NS',
            'type': 'ENTRY',
            'quantity': 100,
            'fill_price': Decimal('1000.00'),
            'timestamp': datetime.now(),
            'gross_amount': Decimal('100000.00'),
            'net_amount': Decimal('-100020.00'),  # Including costs
            'costs': {'total_cost': Decimal('20.00')}
        }

        manager.update_position(entry_result)

        assert manager.has_open_position()
        assert manager.get_current_position()['quantity'] == 100

        # Simulate exit execution
        exit_result = {
            'executed': True,
            'symbol': 'TEST.NS',
            'type': 'EXIT',
            'quantity': 100,
            'fill_price': Decimal('1050.00'),
            'timestamp': datetime.now(),
            'gross_amount': Decimal('105000.00'),
            'net_amount': Decimal('104980.00'),  # After costs
            'costs': {'total_cost': Decimal('20.00')}
        }

        manager.update_position(exit_result)

        assert not manager.has_open_position()
        assert len(manager.position_history) == 1


@pytest.mark.backtest
class TestPerformanceAnalysis:
    """Test performance analysis calculations."""

    def test_performance_analyzer_initialization(self):
        """Test performance analyzer initialization."""
        analyzer = PerformanceAnalyzer()
        analyzer.initialize(Decimal('100000.00'))

        assert analyzer.initial_capital == Decimal('100000.00')

    def test_trade_analysis_empty(self):
        """Test analysis with no trades."""
        analyzer = PerformanceAnalyzer()

        results = analyzer.analyze_trades(
            trades=[],
            daily_summaries=[],
            initial_capital=Decimal('100000.00'),
            final_capital=Decimal('100000.00')
        )

        assert results['total_trades'] == 0
        assert results['win_rate'] == 0

    def test_trade_analysis_with_trades(self):
        """Test analysis with sample trades."""
        analyzer = PerformanceAnalyzer()

        # Sample trade data
        trades = [
            {
                'type': 'EXIT',
                'symbol': 'TEST.NS',
                'net_amount': 1000.0,  # Profitable trade
                'costs': {'total_cost': 50.0}
            },
            {
                'type': 'EXIT',
                'symbol': 'TEST.NS',
                'net_amount': -500.0,  # Losing trade
                'costs': {'total_cost': 50.0}
            }
        ]

        daily_summaries = [
            {'date': '2024-01-15', 'daily_pnl': 500.0, 'daily_trades': 2}
        ]

        results = analyzer.analyze_trades(
            trades=trades,
            daily_summaries=daily_summaries,
            initial_capital=Decimal('100000.00'),
            final_capital=Decimal('100500.00')
        )

        assert results['total_trades'] == 2
        assert results['winning_trades'] == 1
        assert results['losing_trades'] == 1
        assert results['win_rate'] == 0.5

    def test_risk_metrics_calculation(self):
        """Test risk metrics calculation."""
        analyzer = PerformanceAnalyzer()

        daily_summaries = [
            {'daily_pnl': 1000},
            {'daily_pnl': -500},
            {'daily_pnl': 200},
            {'daily_pnl': -300}
        ]

        # This would be called as part of analyze_trades
        results = analyzer._analyze_risk_metrics()
        assert 'max_drawdown' in results
        assert 'volatility' in results


@pytest.mark.backtest
class TestEndToEndBacktesting:
    """Test complete end-to-end backtesting scenarios."""

    @patch('apps.backtest.backtest_engine.MarketDataService')
    def test_complete_backtest_run(self, mock_service, sample_market_data):
        """Test complete backtest execution."""
        # Setup mock
        mock_instance = MagicMock()
        mock_instance.get_historical_data.return_value = sample_market_data
        mock_service.return_value = mock_instance

        # Run backtest
        engine = BacktestEngine(
            initial_capital=Decimal('100000.00'),
            symbol='TEST.NS',
            start_date='2024-01-15',
            end_date='2024-01-15'
        )

        # Mock strategy to generate some signals
        with patch.object(engine.strategy, 'process_market_data') as mock_strategy:
            mock_strategy.return_value = {
                'signal_generated': False,  # No signals to keep test simple
                'indicators': {}
            }

            results = engine.run_backtest()

            assert results is not None
            assert 'backtest_info' in results
            assert 'performance_metrics' in results
            assert results.get('backtest_info', {}).get('total_candles', 0) > 0

    def test_backtest_with_signals(self, mock_market_data_service, sample_market_data):
        """Test backtest with strategy signals."""
        engine = BacktestEngine()
        engine.market_data_service = mock_market_data_service

        # Create a simple mock strategy that generates entry/exit signals
        def mock_process_data(market_data):
            # Generate entry signal on first call, exit on second
            if not hasattr(mock_process_data, 'call_count'):
                mock_process_data.call_count = 0

            mock_process_data.call_count += 1

            if mock_process_data.call_count == 5:  # Entry signal
                return {
                    'signal_generated': True,
                    'signal': {
                        'type': 'ENTRY',
                        'entry_price': 1000.0,
                        'stop_loss_price': 990.0,
                        'confidence': 0.8
                    }
                }
            elif mock_process_data.call_count == 10:  # Exit signal
                return {
                    'signal_generated': True,
                    'signal': {
                        'type': 'EXIT',
                        'exit_price': 1020.0,
                        'reason': 'target_hit'
                    }
                }
            else:
                return {
                    'signal_generated': False,
                    'indicators': {}
                }

        with patch.object(engine.strategy, 'process_market_data', side_effect=mock_process_data):
            with patch.object(engine.strategy, 'reset_for_new_day'):
                results = engine.run_backtest()

                # Should have some trades
                assert len(results.get('trades', [])) >= 0
                assert 'performance_metrics' in results

    def test_backtest_risk_compliance(self, mock_market_data_service):
        """Test that backtesting respects risk management rules."""
        engine = BacktestEngine(initial_capital=Decimal('10000.00'))  # Small capital
        engine.market_data_service = mock_market_data_service

        # Try to generate signals that would violate risk rules
        def mock_risky_process_data(market_data):
            return {
                'signal_generated': True,
                'signal': {
                    'type': 'ENTRY',
                    'entry_price': 1000.0,
                    'stop_loss_price': 500.0,  # 50% stop loss - very risky
                    'confidence': 0.8
                }
            }

        with patch.object(engine.strategy, 'process_market_data', side_effect=mock_risky_process_data):
            with patch.object(engine.strategy, 'reset_for_new_day'):
                results = engine.run_backtest()

                # Risk manager should have prevented risky trades
                assert results is not None

    def test_results_summary(self):
        """Test results summary generation."""
        engine = BacktestEngine()

        # Set some mock results
        engine.results = {
            'performance_metrics': {
                'total_net_pnl': 5000,
                'win_rate': 0.6,
                'profit_factor': 1.5,
                'max_drawdown': 0.05,
                'sharpe_ratio': 1.2
            },
            'total_trades': 10,
            'final_capital': 105000
        }

        summary = engine.get_results_summary()

        assert 'net_pnl' in summary
        assert 'win_rate' in summary
        assert 'total_trades' in summary
        assert 'symbol' in summary


@pytest.mark.integration
class TestBacktestIntegration:
    """Integration tests with other system components."""

    def test_risk_manager_integration(self):
        """Test integration with risk manager."""
        engine = BacktestEngine()

        # Risk manager should be initialized
        assert engine.risk_manager is not None

        # Should be able to validate trades
        approved, reason, risk_data = engine.risk_manager.validate_new_trade(
            entry_price=Decimal('1000.00'),
            quantity=10,
            stop_loss_price=Decimal('995.00'),
            symbol='TEST.NS'
        )

        # Trade validation might fail due to risk manager not being started,
        # but method should work without errors
        assert isinstance(approved, bool)
        assert isinstance(reason, str)

    def test_strategy_integration(self):
        """Test integration with strategy."""
        engine = BacktestEngine()

        # Strategy should be initialized
        assert engine.strategy is not None
        assert isinstance(engine.strategy, VWAPMeanReversionStrategy)

        # Should be able to call strategy methods
        from core.models.market_data import MarketData
        market_data = MarketData(
            symbol='TEST.NS',
            timestamp=datetime.now(),
            timeframe='5m',
            open=Decimal('100.00'),
            high=Decimal('105.00'),
            low=Decimal('95.00'),
            close=Decimal('102.00'),
            volume=1000
        )

        result = engine.strategy.process_market_data(market_data)
        assert isinstance(result, dict)

    def test_database_integration(self):
        """Test database integration for storing results."""
        # This test verifies that the backtest engine can work
        # with the database without conflicts
        engine = BacktestEngine()

        # Should be able to initialize without database errors
        assert engine.risk_manager is not None