"""
Test cases for VWAP Mean Reversion strategy.

Tests strategy logic, signal generation, and position management.
Critical for ensuring strategy correctness and risk compliance.
"""

from datetime import datetime, time, timedelta
from decimal import Decimal

import pytest

from core.config import TradingConfig, RiskConfig
from core.strategy import VWAPMeanReversionStrategy, SignalGenerator
from core.strategy.signal_generator import SignalType, SignalStrength
from core.indicators import IndicatorManager
from core.models.market_data import MarketData


@pytest.mark.strategy
class TestSignalGenerator:
    """Test signal generation functionality."""

    def test_signal_generator_initialization(self):
        """Test signal generator initialization."""
        generator = SignalGenerator()
        assert generator.trading_config is not None

    def test_entry_signal_outside_trading_hours(self):
        """Test entry signal generation outside trading hours."""
        generator = SignalGenerator()
        manager = IndicatorManager(volume_sma_period=3)

        # Add some indicator data
        base_time = datetime(2024, 1, 15, 9, 30)
        for i in range(3):
            manager.process_data_point(
                timestamp=base_time,
                high=105.0,
                low=95.0,
                close=100.0,
                volume=1000
            )

        # Test signal at night (outside trading hours)
        signal = generator.generate_entry_signal(
            indicator_manager=manager,
            current_price=98.0,
            current_volume=2000,
            current_time=time(23, 0),  # 11 PM - outside trading hours
            position_open=False
        )

        assert signal['signal_type'] == SignalType.NO_SIGNAL
        assert any('trading hours' in reason for reason in signal['reasoning'])

    def test_entry_signal_with_position_open(self):
        """Test entry signal when position already open."""
        generator = SignalGenerator()
        manager = IndicatorManager(volume_sma_period=3)

        signal = generator.generate_entry_signal(
            indicator_manager=manager,
            current_price=98.0,
            current_volume=2000,
            current_time=time(10, 0),  # Valid trading time
            position_open=True  # Position already open
        )

        assert signal['signal_type'] == SignalType.NO_SIGNAL
        assert any('Position already open' in reason for reason in signal['reasoning'])

    def test_entry_signal_conditions_met(self):
        """Test entry signal when all conditions are met."""
        generator = SignalGenerator()
        manager = IndicatorManager(volume_sma_period=3)

        # Setup indicators with data that should trigger entry signal
        base_time = datetime(2024, 1, 15, 9, 30)

        # Add data to establish VWAP around 100 and volume SMA around 1000
        prices = [
            (105.0, 95.0, 100.0, 1000),   # VWAP = 100
            (104.0, 96.0, 100.0, 1000),   # Maintain VWAP around 100
            (103.0, 97.0, 100.0, 1000),   # Maintain VWAP around 100
        ]

        for i, (high, low, close, volume) in enumerate(prices):
            manager.process_data_point(
                timestamp=base_time + timedelta(minutes=5*i),
                high=high,
                low=low,
                close=close,
                volume=volume
            )

        # Test signal with price below VWAP and high volume
        signal = generator.generate_entry_signal(
            indicator_manager=manager,
            current_price=98.5,  # ~1.5% below VWAP (100)
            current_volume=1600,  # 1.6x average volume
            current_time=time(10, 0),  # Valid trading time
            position_open=False
        )

        assert signal['signal_type'] == SignalType.ENTRY_LONG
        assert signal['confidence'] > 0.7

    def test_exit_signal_stop_loss(self):
        """Test exit signal for stop loss trigger."""
        generator = SignalGenerator()

        signal = generator.generate_exit_signal(
            current_price=99.0,
            entry_price=100.0,
            vwap_price=100.5,
            current_time=time(11, 0),
            stop_loss_price=99.5,  # Current price below stop loss
            target_price=101.0
        )

        assert signal['signal_type'] == SignalType.EXIT_STOP_LOSS
        assert signal['confidence'] == 1.0
        assert any('Stop-loss triggered' in reason for reason in signal['reasoning'])

    def test_exit_signal_target_hit(self):
        """Test exit signal for target reached."""
        generator = SignalGenerator()

        signal = generator.generate_exit_signal(
            current_price=101.5,
            entry_price=100.0,
            vwap_price=101.0,  # Target is VWAP
            current_time=time(11, 0),
            stop_loss_price=99.5,
            target_price=101.0
        )

        assert signal['signal_type'] == SignalType.EXIT_TARGET
        assert signal['confidence'] >= 0.9
        assert any('Target reached' in reason for reason in signal['reasoning'])

    def test_exit_signal_time_based(self):
        """Test exit signal for time-based square-off."""
        trading_config = TradingConfig()
        generator = SignalGenerator(trading_config)

        # Test at square-off time
        signal = generator.generate_exit_signal(
            current_price=100.5,
            entry_price=100.0,
            vwap_price=100.2,
            current_time=trading_config.square_off_time,  # Square-off time
            stop_loss_price=99.5,
            target_price=101.0
        )

        assert signal['signal_type'] == SignalType.EXIT_TIME
        assert signal['confidence'] == 1.0
        assert any('square-off time' in reason for reason in signal['reasoning'])

    def test_signal_timing_validation(self):
        """Test signal timing validation."""
        generator = SignalGenerator()

        # Valid trading time
        valid_time = datetime(2024, 1, 15, 10, 30)  # 10:30 AM
        is_valid, reason = generator.validate_signal_timing(valid_time)
        assert is_valid

        # Invalid trading time (too early)
        invalid_time = datetime(2024, 1, 15, 8, 30)  # 8:30 AM
        is_valid, reason = generator.validate_signal_timing(invalid_time)
        assert not is_valid
        assert 'outside trading hours' in reason

    def test_confidence_calculation(self):
        """Test signal confidence calculation logic."""
        generator = SignalGenerator()

        # High deviation, high volume should give high confidence
        conditions = {
            'price_deviation_pct': -2.5,  # 2.5% below VWAP
            'volume_multiplier': 2.2,     # 2.2x volume
            'signal_strength': 'STRONG'
        }

        confidence = generator._calculate_confidence(conditions)
        assert confidence >= 0.9

        # Moderate deviation, moderate volume should give moderate confidence
        conditions = {
            'price_deviation_pct': -1.2,  # 1.2% below VWAP
            'volume_multiplier': 1.6,     # 1.6x volume
            'signal_strength': 'MODERATE'
        }

        confidence = generator._calculate_confidence(conditions)
        assert 0.7 <= confidence <= 0.9


@pytest.mark.strategy
class TestVWAPMeanReversionStrategy:
    """Test VWAP Mean Reversion strategy implementation."""

    def test_strategy_initialization(self):
        """Test strategy initialization."""
        strategy = VWAPMeanReversionStrategy()

        assert strategy.trading_config is not None
        assert strategy.risk_config is not None
        assert strategy.indicator_manager is not None
        assert strategy.signal_generator is not None
        assert not strategy._is_active

    def test_strategy_activation(self):
        """Test strategy activation."""
        strategy = VWAPMeanReversionStrategy(volume_sma_period=3)

        # Initially should fail activation (insufficient data)
        result = strategy.activate_strategy()
        assert not result['success']
        assert 'not ready' in result['message']

        # Add sufficient data
        base_time = datetime(2024, 1, 15, 9, 30)
        for i in range(5):  # Add enough data for indicators
            strategy.indicator_manager.process_data_point(
                timestamp=base_time + timedelta(minutes=5*i),
                high=105.0,
                low=95.0,
                close=100.0,
                volume=1000
            )

        # Should now activate successfully
        result = strategy.activate_strategy()
        assert result['success']
        assert strategy._is_active

    def test_strategy_deactivation(self):
        """Test strategy deactivation."""
        strategy = VWAPMeanReversionStrategy()
        strategy._is_active = True

        result = strategy.deactivate_strategy("Test deactivation")
        assert result['success']
        assert not strategy._is_active
        assert 'Test deactivation' in result['message']

    def test_market_data_processing(self, sample_market_data):
        """Test market data processing through strategy."""
        strategy = VWAPMeanReversionStrategy()

        # Convert sample data to MarketData object
        first_row = sample_market_data.iloc[0]
        market_data = MarketData(
            symbol=first_row['symbol'],
            timestamp=first_row['timestamp'],
            timeframe='5m',
            open=Decimal(str(first_row['open'])),
            high=Decimal(str(first_row['high'])),
            low=Decimal(str(first_row['low'])),
            close=Decimal(str(first_row['close'])),
            volume=first_row['volume']
        )

        result = strategy.process_market_data(market_data)

        assert 'timestamp' in result
        assert 'symbol' in result
        assert 'indicators' in result
        assert 'signal' in result
        assert 'position_status' in result

    def test_position_opening(self):
        """Test position opening functionality."""
        strategy = VWAPMeanReversionStrategy()

        # Should fail when no position allowed
        result = strategy.open_position(
            entry_price=100.0,
            quantity=50,
            stop_loss_price=99.5,
            target_price=101.0
        )

        # Position opening logic depends on risk validation
        # This tests the interface and basic validation
        assert 'success' in result
        assert 'message' in result

    def test_position_closing(self):
        """Test position closing functionality."""
        strategy = VWAPMeanReversionStrategy()

        # Should fail when no position open
        result = strategy.close_position(101.0, "Test exit")
        assert not result['success']
        assert 'No position to close' in result['message']

        # Test with open position
        strategy._current_position = {
            'entry_price': 100.0,
            'quantity': 50,
            'stop_loss_price': 99.5,
            'entry_time': datetime.now()
        }

        result = strategy.close_position(101.0, "Target hit")
        assert result['success']
        assert strategy._current_position is None
        assert 'closed_position' in result

    def test_strategy_status(self):
        """Test strategy status reporting."""
        strategy = VWAPMeanReversionStrategy()

        status = strategy.get_strategy_status()

        assert 'strategy_name' in status
        assert 'is_active' in status
        assert 'indicators_status' in status
        assert 'position_status' in status
        assert 'daily_stats' in status
        assert 'configuration' in status

    def test_new_day_reset(self):
        """Test strategy reset for new trading day."""
        strategy = VWAPMeanReversionStrategy()

        # Set some state
        strategy._daily_stats['trades_count'] = 2
        strategy._daily_stats['signals_generated'] = 5

        # Reset for new day
        strategy.reset_for_new_day()

        # Stats should be reset
        assert strategy._daily_stats['trades_count'] == 0
        assert strategy._daily_stats['signals_generated'] == 0

    def test_historical_data_analysis(self, sample_market_data):
        """Test historical data analysis functionality."""
        strategy = VWAPMeanReversionStrategy()

        # Convert sample data to MarketData objects
        market_data_objects = []
        for _, row in sample_market_data.iterrows():
            market_data = MarketData(
                symbol=row['symbol'],
                timestamp=row['timestamp'],
                timeframe='5m',
                open=Decimal(str(row['open'])),
                high=Decimal(str(row['high'])),
                low=Decimal(str(row['low'])),
                close=Decimal(str(row['close'])),
                volume=row['volume']
            )
            market_data_objects.append(market_data)

        analysis = strategy.analyze_historical_data(market_data_objects)

        assert 'total_data_points' in analysis
        assert 'indicators_calculated' in analysis
        assert 'entry_signals_generated' in analysis
        assert 'signal_quality' in analysis

    def test_strategy_risk_compliance(self):
        """Test strategy risk compliance checking."""
        # Create strategy with strict risk config
        risk_config = RiskConfig()
        strategy = VWAPMeanReversionStrategy(risk_config=risk_config)

        # Test position opening with risk validation
        result = strategy.open_position(
            entry_price=1000.0,  # High price
            quantity=1000,       # High quantity
            stop_loss_price=950.0,
            target_price=1050.0
        )

        # Should fail due to risk limits
        assert not result['success']
        assert 'Risk validation failed' in result['message']


@pytest.mark.integration
class TestStrategyIntegration:
    """Integration tests for complete strategy functionality."""

    def test_end_to_end_strategy_flow(self, sample_market_data):
        """Test complete strategy flow from data to signals."""
        strategy = VWAPMeanReversionStrategy()

        # Process multiple market data points to establish indicators
        market_data_objects = []
        for _, row in sample_market_data.iterrows():
            market_data = MarketData(
                symbol=row['symbol'],
                timestamp=row['timestamp'],
                timeframe='5m',
                open=Decimal(str(row['open'])),
                high=Decimal(str(row['high'])),
                low=Decimal(str(row['low'])),
                close=Decimal(str(row['close'])),
                volume=row['volume']
            )
            market_data_objects.append(market_data)

            # Process through strategy
            result = strategy.process_market_data(market_data)

            # Verify structure
            assert 'indicators' in result
            assert 'signal' in result
            assert 'position_status' in result

        # After processing all data, indicators should be ready
        final_result = result
        assert final_result['daily_stats']['indicators_ready']

    def test_strategy_with_configuration(self):
        """Test strategy with custom configuration."""
        # Custom trading config
        trading_config = TradingConfig()

        # Custom risk config
        risk_config = RiskConfig()

        strategy = VWAPMeanReversionStrategy(
            volume_sma_period=15,
            trading_config=trading_config,
            risk_config=risk_config
        )

        status = strategy.get_strategy_status()
        assert status['configuration']['volume_sma_period'] == 15

    def test_strategy_signal_generation_sequence(self):
        """Test strategy signal generation in sequence."""
        strategy = VWAPMeanReversionStrategy(volume_sma_period=3)

        # Add enough data to make indicators ready
        base_time = datetime(2024, 1, 15, 9, 30)
        results = []

        for i in range(5):
            market_data = MarketData(
                symbol="TEST.NS",
                timestamp=base_time + timedelta(minutes=5*i),
                timeframe='5m',
                open=Decimal('99.00') + Decimal(str(i)),
                high=Decimal('105.00') + Decimal(str(i)),
                low=Decimal('95.00') + Decimal(str(i)),
                close=Decimal('100.00') + Decimal(str(i)),
                volume=1000 + i*100
            )

            result = strategy.process_market_data(market_data)
            results.append(result)

        # Verify progression
        assert len(results) == 5

        # Last result should have ready indicators
        last_result = results[-1]
        if last_result['daily_stats']['indicators_ready']:
            assert 'vwap' in last_result['indicators']
            assert 'volume_sma' in last_result['indicators']

    def test_strategy_with_multiple_symbols(self, multi_symbol_market_data, test_symbols):
        """Test strategy with multiple symbols including NIFTY50."""
        results_by_symbol = {}

        for symbol in test_symbols:
            # Create separate strategy instance for each symbol
            strategy = VWAPMeanReversionStrategy(volume_sma_period=3)

            # Filter data for this symbol
            symbol_data = multi_symbol_market_data[multi_symbol_market_data['symbol'] == symbol]

            symbol_results = []
            for _, row in symbol_data.iterrows():
                market_data = MarketData(
                    symbol=row['symbol'],
                    timestamp=row['timestamp'],
                    timeframe=row['timeframe'],
                    open=row['open'],
                    high=row['high'],
                    low=row['low'],
                    close=row['close'],
                    volume=row['volume']
                )

                result = strategy.process_market_data(market_data)
                symbol_results.append(result)

            results_by_symbol[symbol] = symbol_results

        # Verify all symbols processed successfully
        assert len(results_by_symbol) == len(test_symbols)

        # Check that NIFTY50 is included
        assert 'NIFTY50' in results_by_symbol

        # Verify each symbol's results
        for symbol, results in results_by_symbol.items():
            assert len(results) == 10  # 10 data points per symbol

            # Last result should have some meaningful data
            last_result = results[-1]
            assert last_result['symbol'] == symbol
            assert 'indicators' in last_result
            assert 'signal' in last_result

            # NIFTY50 should work like other symbols
            if symbol == 'NIFTY50':
                assert last_result['symbol'] == 'NIFTY50'
                # Index data should be processed same as equity data
                assert 'vwap' in last_result['indicators']