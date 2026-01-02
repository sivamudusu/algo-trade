"""
Test cases for technical indicators.

Tests VWAP calculation, Volume SMA, and indicator management.
Critical for ensuring accurate signal generation.
"""

from datetime import datetime, timedelta
from decimal import Decimal

import pytest

from core.indicators import VWAPCalculator, VolumeSMACalculator, IndicatorManager
from core.models.market_data import MarketData


@pytest.mark.indicators
class TestVWAPCalculator:
    """Test VWAP calculation functionality."""

    def test_vwap_single_datapoint(self):
        """Test VWAP calculation with single data point."""
        calculator = VWAPCalculator()

        vwap = calculator.add_data_point(
            timestamp=datetime(2024, 1, 15, 9, 30),
            high=Decimal('105.00'),
            low=Decimal('95.00'),
            close=Decimal('100.00'),
            volume=1000
        )

        # VWAP should equal typical price for single data point
        expected_typical_price = (Decimal('105.00') + Decimal('95.00') + Decimal('100.00')) / 3
        assert vwap == expected_typical_price

    def test_vwap_multiple_datapoints(self):
        """Test VWAP calculation with multiple data points."""
        calculator = VWAPCalculator()
        base_time = datetime(2024, 1, 15, 9, 30)

        # First data point
        vwap1 = calculator.add_data_point(
            timestamp=base_time,
            high=Decimal('105.00'),
            low=Decimal('95.00'),
            close=Decimal('100.00'),
            volume=1000
        )

        # Second data point
        vwap2 = calculator.add_data_point(
            timestamp=base_time + timedelta(minutes=5),
            high=Decimal('110.00'),
            low=Decimal('100.00'),
            close=Decimal('105.00'),
            volume=2000
        )

        # Verify VWAP is cumulative weighted average
        typical_price1 = Decimal('100.00')  # (105+95+100)/3
        typical_price2 = Decimal('105.00')  # (110+100+105)/3

        expected_vwap = (
            (typical_price1 * 1000 + typical_price2 * 2000) / (1000 + 2000)
        )

        assert abs(vwap2 - expected_vwap) < Decimal('0.01')

    def test_vwap_intraday_reset(self):
        """Test VWAP resets for new trading day."""
        calculator = VWAPCalculator()

        # Add data point on first day
        vwap_day1 = calculator.add_data_point(
            timestamp=datetime(2024, 1, 15, 9, 30),
            high=Decimal('105.00'),
            low=Decimal('95.00'),
            close=Decimal('100.00'),
            volume=1000
        )

        # Add data point on second day (should reset)
        vwap_day2 = calculator.add_data_point(
            timestamp=datetime(2024, 1, 16, 9, 30),  # Next day
            high=Decimal('110.00'),
            low=Decimal('100.00'),
            close=Decimal('105.00'),
            volume=2000
        )

        # VWAP should reset to typical price of new day's first candle
        expected_day2_vwap = (Decimal('110.00') + Decimal('100.00') + Decimal('105.00')) / 3
        assert vwap_day2 == expected_day2_vwap

    def test_vwap_invalid_data(self):
        """Test VWAP calculation with invalid data."""
        calculator = VWAPCalculator()

        # Test zero volume
        with pytest.raises(ValueError, match="Volume must be positive"):
            calculator.add_data_point(
                timestamp=datetime.now(),
                high=Decimal('105.00'),
                low=Decimal('95.00'),
                close=Decimal('100.00'),
                volume=0
            )

        # Test negative price
        with pytest.raises(ValueError, match="All prices must be positive"):
            calculator.add_data_point(
                timestamp=datetime.now(),
                high=Decimal('-105.00'),
                low=Decimal('95.00'),
                close=Decimal('100.00'),
                volume=1000
            )

        # Test invalid OHLC relationship
        with pytest.raises(ValueError, match="Invalid OHLC relationship"):
            calculator.add_data_point(
                timestamp=datetime.now(),
                high=Decimal('95.00'),  # High < Low
                low=Decimal('105.00'),
                close=Decimal('100.00'),
                volume=1000
            )

    def test_price_deviation_calculation(self):
        """Test price deviation from VWAP calculation."""
        calculator = VWAPCalculator()

        # Add data point to establish VWAP
        vwap = calculator.add_data_point(
            timestamp=datetime(2024, 1, 15, 9, 30),
            high=Decimal('105.00'),
            low=Decimal('95.00'),
            close=Decimal('100.00'),
            volume=1000
        )

        # Test price 1% below VWAP
        price_below = vwap * Decimal('0.99')
        deviation = calculator.get_price_deviation(price_below)
        assert abs(deviation - (-1.0)) < 0.01

        # Test price 2% above VWAP
        price_above = vwap * Decimal('1.02')
        deviation = calculator.get_price_deviation(price_above)
        assert abs(deviation - 2.0) < 0.01

    def test_vwap_threshold_check(self):
        """Test VWAP threshold checking."""
        calculator = VWAPCalculator()

        vwap = calculator.add_data_point(
            timestamp=datetime(2024, 1, 15, 9, 30),
            high=Decimal('105.00'),
            low=Decimal('95.00'),
            close=Decimal('100.00'),
            volume=1000
        )

        # Price 1.5% below VWAP should trigger 1% threshold
        price_below = vwap * Decimal('0.985')  # 1.5% below
        assert calculator.is_below_vwap_threshold(price_below, 1.0)

        # Price 0.5% below VWAP should not trigger 1% threshold
        price_slightly_below = vwap * Decimal('0.995')  # 0.5% below
        assert not calculator.is_below_vwap_threshold(price_slightly_below, 1.0)


@pytest.mark.indicators
class TestVolumeSMACalculator:
    """Test Volume SMA calculation functionality."""

    def test_volume_sma_single_period(self):
        """Test Volume SMA with single period."""
        calculator = VolumeSMACalculator(period=1)

        sma = calculator.add_volume(datetime.now(), 1000)
        assert sma == 1000.0

    def test_volume_sma_multiple_periods(self):
        """Test Volume SMA with multiple periods."""
        calculator = VolumeSMACalculator(period=3)
        base_time = datetime(2024, 1, 15, 9, 30)

        volumes = [1000, 1500, 2000]
        for i, volume in enumerate(volumes):
            sma = calculator.add_volume(
                base_time + timedelta(minutes=5*i),
                volume
            )

        # After 3 periods, SMA should be average of all volumes
        expected_sma = sum(volumes) / len(volumes)
        assert sma == expected_sma

    def test_volume_sma_rolling_window(self):
        """Test Volume SMA rolling window functionality."""
        calculator = VolumeSMACalculator(period=3)
        base_time = datetime(2024, 1, 15, 9, 30)

        # Add 5 data points (more than period)
        volumes = [1000, 1500, 2000, 2500, 3000]
        for i, volume in enumerate(volumes):
            sma = calculator.add_volume(
                base_time + timedelta(minutes=5*i),
                volume
            )

        # SMA should be average of last 3 volumes
        expected_sma = (2000 + 2500 + 3000) / 3
        assert sma == expected_sma

    def test_volume_multiplier_calculation(self):
        """Test volume multiplier calculation."""
        calculator = VolumeSMACalculator(period=3)
        base_time = datetime(2024, 1, 15, 9, 30)

        # Establish SMA
        volumes = [1000, 1500, 2000]
        for i, volume in enumerate(volumes):
            calculator.add_volume(
                base_time + timedelta(minutes=5*i),
                volume
            )

        current_sma = calculator.get_current_sma()
        assert current_sma == 1500.0

        # Test volume multiplier
        multiplier = calculator.get_volume_multiplier(3000)
        assert multiplier == 2.0  # 3000 / 1500

    def test_high_volume_detection(self):
        """Test high volume detection."""
        calculator = VolumeSMACalculator(period=3)
        base_time = datetime(2024, 1, 15, 9, 30)

        # Establish SMA baseline
        volumes = [1000, 1000, 1000]
        for i, volume in enumerate(volumes):
            calculator.add_volume(
                base_time + timedelta(minutes=5*i),
                volume
            )

        # Test volume above threshold (1.5x)
        assert calculator.is_high_volume(1600, 1.5)  # 1.6x > 1.5x threshold

        # Test volume below threshold
        assert not calculator.is_high_volume(1400, 1.5)  # 1.4x < 1.5x threshold

    def test_volume_sma_insufficient_data(self):
        """Test Volume SMA with insufficient data."""
        calculator = VolumeSMACalculator(period=5)

        # Add only 2 data points
        calculator.add_volume(datetime.now(), 1000)
        calculator.add_volume(datetime.now(), 1500)

        # Should have sufficient data check
        assert not calculator.is_sma_complete()
        assert calculator.has_sufficient_data()  # >50% of required periods

    def test_volume_sma_invalid_data(self):
        """Test Volume SMA with invalid data."""
        calculator = VolumeSMACalculator(period=3)

        # Test negative volume
        with pytest.raises(ValueError, match="Volume cannot be negative"):
            calculator.add_volume(datetime.now(), -1000)

        # Test invalid period
        with pytest.raises(ValueError, match="Period must be at least 1"):
            VolumeSMACalculator(period=0)


@pytest.mark.indicators
class TestIndicatorManager:
    """Test indicator manager coordination."""

    def test_indicator_manager_initialization(self):
        """Test indicator manager initialization."""
        manager = IndicatorManager(volume_sma_period=20)

        assert manager.volume_sma_period == 20
        assert manager.vwap_calculator is not None
        assert manager.volume_sma_calculator is not None

    def test_single_datapoint_processing(self):
        """Test processing single market data point."""
        manager = IndicatorManager(volume_sma_period=3)

        result = manager.process_data_point(
            timestamp=datetime(2024, 1, 15, 9, 30),
            high=105.0,
            low=95.0,
            close=100.0,
            volume=1000
        )

        assert 'vwap' in result
        assert 'volume_sma' in result
        assert 'price_deviation_pct' in result
        assert 'timestamp' in result

    def test_multiple_datapoints_processing(self, sample_market_data):
        """Test processing multiple market data points."""
        manager = IndicatorManager(volume_sma_period=5)

        # Convert DataFrame to MarketData objects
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

        df = manager.calculate_indicators_from_data(market_data_objects)

        assert not df.empty
        assert 'vwap' in df.columns
        assert 'volume_sma' in df.columns
        assert len(df) == len(sample_market_data)

    def test_entry_signal_generation(self, sample_market_data):
        """Test entry signal generation."""
        manager = IndicatorManager(volume_sma_period=3)

        # Convert to MarketData objects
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

        # Calculate indicators
        indicators_df = manager.calculate_indicators_from_data(market_data_objects)

        # Generate signals
        signals_df = manager.generate_entry_signals(indicators_df)

        assert 'entry_signal' in signals_df.columns
        assert 'vwap_condition' in signals_df.columns
        assert 'volume_condition' in signals_df.columns
        assert 'signal_strength' in signals_df.columns

    def test_signal_conditions_check(self):
        """Test current signal conditions checking."""
        manager = IndicatorManager(volume_sma_period=3)

        # Add some data points first
        base_time = datetime(2024, 1, 15, 9, 30)
        volumes = [1000, 1500, 2000]

        for i, volume in enumerate(volumes):
            manager.process_data_point(
                timestamp=base_time + timedelta(minutes=5*i),
                high=105.0,
                low=95.0,
                close=100.0,
                volume=volume
            )

        # Check signal conditions
        conditions = manager.get_signal_conditions(
            current_price=98.0,  # Below VWAP
            current_volume=2500,  # High volume
        )

        assert conditions['ready'] is True
        assert 'current_vwap' in conditions
        assert 'price_deviation_pct' in conditions
        assert 'volume_multiplier' in conditions

    def test_manager_readiness(self):
        """Test manager readiness for signals."""
        manager = IndicatorManager(volume_sma_period=3)

        # Initially not ready
        assert not manager.is_ready_for_signals()

        # Add sufficient data
        base_time = datetime(2024, 1, 15, 9, 30)
        for i in range(3):
            manager.process_data_point(
                timestamp=base_time + timedelta(minutes=5*i),
                high=105.0,
                low=95.0,
                close=100.0,
                volume=1000 + i*100
            )

        # Should be ready now
        assert manager.is_ready_for_signals()

    def test_new_day_reset(self):
        """Test indicator reset for new trading day."""
        manager = IndicatorManager(volume_sma_period=3)

        # Add data for first day
        day1_time = datetime(2024, 1, 15, 9, 30)
        manager.process_data_point(
            timestamp=day1_time,
            high=105.0,
            low=95.0,
            close=100.0,
            volume=1000
        )

        # Verify VWAP exists
        assert manager.vwap_calculator.get_current_vwap() is not None

        # Process data for new day (VWAP should auto-reset)
        day2_time = datetime(2024, 1, 16, 9, 30)
        result = manager.process_data_point(
            timestamp=day2_time,
            high=110.0,
            low=100.0,
            close=105.0,
            volume=1500
        )

        # VWAP should be fresh calculation for new day
        expected_vwap = (110.0 + 100.0 + 105.0) / 3
        assert abs(result['vwap'] - expected_vwap) < 0.01


@pytest.mark.integration
class TestIndicatorIntegration:
    """Integration tests for indicator components."""

    def test_end_to_end_indicator_flow(self, sample_market_data):
        """Test complete indicator calculation flow."""
        manager = IndicatorManager(volume_sma_period=5)

        # Process all sample data
        results = []
        for _, row in sample_market_data.iterrows():
            result = manager.process_data_point(
                timestamp=row['timestamp'],
                high=float(row['high']),
                low=float(row['low']),
                close=float(row['close']),
                volume=row['volume']
            )
            results.append(result)

        # Verify indicators are calculated
        assert len(results) == len(sample_market_data)

        # Check last result has all indicators
        last_result = results[-1]
        assert last_result['vwap'] > 0
        assert last_result['volume_sma'] is not None
        assert 'price_deviation_pct' in last_result
        assert 'is_below_vwap_threshold' in last_result
        assert 'is_high_volume' in last_result