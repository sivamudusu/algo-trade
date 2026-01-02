"""
Test cases for core trading models.

Tests data model integrity, constraints, and business logic.
Critical for ensuring database consistency and trading safety.
"""

from datetime import datetime, date
from decimal import Decimal

import pytest

from core.models.trading import Position, Order, Trade, PositionSide, OrderStatus
from core.models.market_data import MarketData, Indicators
from core.models.risk_management import DailyRiskSummary, RiskEvent
from core.models.system import SystemConfig, SystemHealth


class TestMarketDataModels:
    """Test market data models."""

    def test_market_data_creation(self, db_session):
        """Test creating valid market data record."""
        market_data = MarketData(
            symbol="TEST.NS",
            timestamp=datetime(2024, 1, 15, 9, 30),
            timeframe="5m",
            open=Decimal("1000.00"),
            high=Decimal("1005.00"),
            low=Decimal("995.00"),
            close=Decimal("1002.00"),
            volume=10000
        )

        db_session.add(market_data)
        db_session.commit()

        assert market_data.id is not None
        assert market_data.symbol == "TEST.NS"
        assert market_data.is_valid_candle()

    def test_market_data_ohlc_validation(self):
        """Test OHLC data validation."""
        # Valid candle
        valid_data = MarketData(
            symbol="TEST.NS",
            timestamp=datetime.now(),
            open=Decimal("100.00"),
            high=Decimal("105.00"),
            low=Decimal("95.00"),
            close=Decimal("102.00"),
            volume=1000
        )
        assert valid_data.is_valid_candle()

        # Invalid candle - high < open
        invalid_data = MarketData(
            symbol="TEST.NS",
            timestamp=datetime.now(),
            open=Decimal("100.00"),
            high=Decimal("95.00"),  # Invalid
            low=Decimal("90.00"),
            close=Decimal("98.00"),
            volume=1000
        )
        assert not invalid_data.is_valid_candle()

    def test_indicators_signal_strength(self, db_session):
        """Test indicator signal strength calculation."""
        # Strong signal
        strong_indicator = Indicators(
            symbol="TEST.NS",
            timestamp=datetime.now(),
            vwap=Decimal("1000.00"),
            price_deviation_pct=Decimal("-2.5")  # 2.5% below VWAP
        )

        assert strong_indicator.get_signal_strength() == "STRONG"
        assert strong_indicator.is_below_vwap_threshold

        # Moderate signal
        moderate_indicator = Indicators(
            symbol="TEST.NS",
            timestamp=datetime.now(),
            vwap=Decimal("1000.00"),
            price_deviation_pct=Decimal("-1.2")  # 1.2% below VWAP
        )

        assert moderate_indicator.get_signal_strength() == "MODERATE"
        assert moderate_indicator.is_below_vwap_threshold


class TestTradingModels:
    """Test trading models (Position, Order, Trade)."""

    def test_position_creation(self, db_session):
        """Test creating a valid position."""
        position = Position(
            symbol="TEST.NS",
            side=PositionSide.BUY.value,
            quantity=100,
            entry_price=Decimal("1000.00"),
            stop_loss_price=Decimal("995.00"),
            target_price=Decimal("1010.00"),
            max_loss_amount=Decimal("500.00"),
            position_size_pct=Decimal("0.005"),  # 0.5%
            opened_at=datetime.now()
        )

        db_session.add(position)
        db_session.commit()

        assert position.id is not None
        assert position.is_risk_compliant
        assert position.status == "OPEN"

    def test_position_risk_compliance(self):
        """Test position risk compliance validation."""
        # Compliant position
        compliant_position = Position(
            symbol="TEST.NS",
            side=PositionSide.BUY.value,
            quantity=50,
            entry_price=Decimal("1000.00"),
            stop_loss_price=Decimal("995.00"),
            max_loss_amount=Decimal("250.00"),
            position_size_pct=Decimal("0.004"),  # 0.4% - within limit
            opened_at=datetime.now()
        )

        assert compliant_position.is_risk_compliant

        # Non-compliant position - exceeds size limit
        non_compliant_position = Position(
            symbol="TEST.NS",
            side=PositionSide.BUY.value,
            quantity=100,
            entry_price=Decimal("1000.00"),
            stop_loss_price=Decimal("995.00"),
            max_loss_amount=Decimal("600.00"),
            position_size_pct=Decimal("0.006"),  # 0.6% - exceeds 0.5% limit
            opened_at=datetime.now()
        )

        assert not non_compliant_position.is_risk_compliant

    def test_position_pnl_calculation(self):
        """Test position PnL calculation."""
        position = Position(
            symbol="TEST.NS",
            side=PositionSide.BUY.value,
            quantity=100,
            entry_price=Decimal("1000.00"),
            stop_loss_price=Decimal("995.00"),
            opened_at=datetime.now()
        )

        # Update with profitable price
        position.update_unrealized_pnl(Decimal("1010.00"))
        assert position.unrealized_pnl == Decimal("1000.00")  # (1010-1000) * 100

        # Update with losing price
        position.update_unrealized_pnl(Decimal("990.00"))
        assert position.unrealized_pnl == Decimal("-1000.00")  # (990-1000) * 100

    def test_order_lifecycle(self, db_session, sample_position):
        """Test order lifecycle states."""
        order = Order(
            position_id=sample_position.id,
            client_order_id="TEST_ORDER_001",
            symbol="TEST.NS",
            side="BUY",
            quantity=100,
            order_type="MARKET",
            status=OrderStatus.CREATED.value
        )

        db_session.add(order)
        db_session.commit()

        # Test initial state
        assert not order.is_risk_approved
        assert not order.is_filled
        assert order.can_be_cancelled()

        # Approve order
        order.risk_approved = True
        order.status = OrderStatus.RISK_APPROVED.value
        assert order.is_risk_approved

        # Fill order
        order.status = OrderStatus.FILLED.value
        order.filled_quantity = 100
        order.filled_price = Decimal("1000.00")
        assert order.is_filled
        assert order.fill_percentage == 100.0

    def test_order_risk_validation_required(self, db_session):
        """Test that orders require risk approval."""
        order = Order(
            client_order_id="TEST_ORDER_002",
            symbol="TEST.NS",
            side="BUY",
            quantity=100,
            order_type="MARKET"
        )

        db_session.add(order)
        db_session.commit()

        # Order should not be risk approved by default
        assert not order.is_risk_approved
        assert order.risk_approved is False


class TestRiskManagementModels:
    """Test risk management models."""

    def test_daily_risk_summary_creation(self, db_session):
        """Test daily risk summary creation."""
        risk_summary = DailyRiskSummary(
            trading_date=date.today(),
            capital_at_start=Decimal("100000.00"),
            current_capital=Decimal("100000.00"),
            daily_loss_limit=Decimal("1000.00"),
            max_position_size=Decimal("500.00"),
            trades_taken=0,
            max_trades_allowed=3,
            last_updated=datetime.now()
        )

        db_session.add(risk_summary)
        db_session.commit()

        assert risk_summary.id is not None
        assert risk_summary.remaining_trades == 3
        assert not risk_summary.is_at_daily_limit
        assert not risk_summary.is_at_trade_limit

    def test_risk_position_validation(self, daily_risk_summary):
        """Test position size validation."""
        # Valid position size
        can_trade, reason = daily_risk_summary.can_take_new_position(Decimal("400.00"))
        assert can_trade
        assert "Risk check passed" in reason

        # Position size too large
        can_trade, reason = daily_risk_summary.can_take_new_position(Decimal("600.00"))
        assert not can_trade
        assert "exceeds limit" in reason

        # Daily limit reached
        daily_risk_summary.total_pnl = Decimal("-1000.00")  # Hit daily loss limit
        can_trade, reason = daily_risk_summary.can_take_new_position(Decimal("100.00"))
        assert not can_trade
        assert "Daily loss limit" in reason

    def test_risk_trade_count_limits(self, daily_risk_summary):
        """Test trade count limits."""
        # Take maximum allowed trades
        for _ in range(3):
            assert daily_risk_summary.increment_trade_count()

        # Should be at limit now
        assert daily_risk_summary.is_at_trade_limit

        # Next trade should fail
        assert not daily_risk_summary.increment_trade_count()
        assert daily_risk_summary.algo_disabled

    def test_risk_daily_loss_monitoring(self, daily_risk_summary):
        """Test daily loss limit monitoring."""
        # Update PnL to approach limit
        daily_risk_summary.update_pnl(Decimal("-500.00"), Decimal("0.00"))
        assert not daily_risk_summary.is_at_daily_limit
        assert daily_risk_summary.trading_enabled

        # Breach daily limit
        daily_risk_summary.update_pnl(Decimal("-600.00"), Decimal("0.00"))
        assert daily_risk_summary.is_at_daily_limit
        assert daily_risk_summary.daily_limit_breached
        assert not daily_risk_summary.trading_enabled
        assert daily_risk_summary.algo_disabled

    def test_risk_event_creation(self, db_session):
        """Test risk event logging."""
        risk_event = RiskEvent.create_critical(
            event_type="DAILY_LIMIT_BREACH",
            message="Daily loss limit exceeded",
            context={'loss_amount': 1200.00}
        )

        db_session.add(risk_event)
        db_session.commit()

        assert risk_event.is_critical
        assert risk_event.requires_immediate_action


class TestSystemModels:
    """Test system configuration and health models."""

    def test_system_config_type_conversion(self, db_session):
        """Test system configuration type conversion."""
        # Test decimal configuration
        decimal_config = SystemConfig(
            config_key="TEST_DECIMAL",
            config_value="0.005",
            config_type="DECIMAL",
            description="Test decimal value"
        )

        assert decimal_config.get_typed_value() == 0.005

        # Test boolean configuration
        bool_config = SystemConfig(
            config_key="TEST_BOOLEAN",
            config_value="true",
            config_type="BOOLEAN",
            description="Test boolean value"
        )

        assert bool_config.get_typed_value() is True

        # Test integer configuration
        int_config = SystemConfig(
            config_key="TEST_INTEGER",
            config_value="3",
            config_type="INTEGER",
            description="Test integer value"
        )

        assert int_config.get_typed_value() == 3

    def test_system_health_monitoring(self, db_session):
        """Test system health component monitoring."""
        health = SystemHealth(
            component="test_component",
            status="HEALTHY",
            message="Component is working fine",
            response_time_ms=50,
            last_check=datetime.now()
        )

        db_session.add(health)
        db_session.commit()

        assert health.is_healthy
        assert not health.needs_attention

        # Update to critical status
        health.update_status("CRITICAL", "Component has failed")
        assert not health.is_healthy
        assert health.needs_attention


@pytest.mark.risk
class TestRiskModelConstraints:
    """Test risk model database constraints."""

    def test_position_size_constraint(self, db_session):
        """Test position size constraint enforcement."""
        with pytest.raises(Exception):  # Should violate constraint
            position = Position(
                symbol="TEST.NS",
                side="BUY",
                quantity=100,
                entry_price=Decimal("1000.00"),
                stop_loss_price=Decimal("995.00"),
                position_size_pct=Decimal("0.010"),  # 1% - exceeds 0.5% limit
                opened_at=datetime.now()
            )
            db_session.add(position)
            db_session.commit()

    def test_positive_quantity_constraint(self, db_session):
        """Test positive quantity constraint."""
        with pytest.raises(Exception):  # Should violate constraint
            position = Position(
                symbol="TEST.NS",
                side="BUY",
                quantity=-100,  # Negative quantity
                entry_price=Decimal("1000.00"),
                stop_loss_price=Decimal("995.00"),
                position_size_pct=Decimal("0.005"),
                opened_at=datetime.now()
            )
            db_session.add(position)
            db_session.commit()

    def test_valid_order_status_constraint(self, db_session):
        """Test order status constraint."""
        with pytest.raises(Exception):  # Should violate constraint
            order = Order(
                client_order_id="TEST_ORDER_003",
                symbol="TEST.NS",
                side="BUY",
                quantity=100,
                status="INVALID_STATUS"  # Invalid status
            )
            db_session.add(order)
            db_session.commit()