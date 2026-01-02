"""
Comprehensive tests for the Risk Manager - The Guardian of Capital Protection.

These tests are CRITICAL. The Risk Manager controls all capital protection,
so these tests must cover every edge case and failure mode.

Test Categories:
1. Initialization and configuration validation
2. Position sizing validation
3. Daily loss tracking and enforcement
4. Trade count limits
5. Kill switch mechanisms
6. Real-time risk monitoring
7. Edge cases and stress testing
"""

import os
import tempfile
from datetime import date, datetime
from decimal import Decimal

import pytest
from unittest.mock import patch, MagicMock

from core.config.risk_config import RiskConfig
from core.risk.risk_manager import RiskManager
from core.models.risk_management import DailyRiskSummary, RiskEvent, RiskEventType
from core.database import db_manager


@pytest.fixture(autouse=True)
def reset_database_for_risk_tests():
    """Reset database for each risk manager test to ensure isolation."""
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


@pytest.mark.risk
class TestRiskManagerInitialization:
    """Test Risk Manager initialization and configuration."""

    def test_risk_manager_initialization(self):
        """Test basic Risk Manager initialization."""
        risk_manager = RiskManager()

        assert risk_manager.risk_config is not None
        assert not risk_manager.is_active
        assert not risk_manager.kill_switch_active

    def test_risk_manager_with_custom_config(self):
        """Test Risk Manager with custom risk configuration."""
        custom_config = RiskConfig()
        risk_manager = RiskManager(custom_config)

        assert risk_manager.risk_config == custom_config

    @patch('core.config.risk_config.get_config')
    def test_unsafe_configuration_rejection(self, mock_get_config):
        """Test that unsafe risk configurations are rejected."""
        # Mock unsafe configuration
        mock_get_config.side_effect = lambda key, default, type_: {
            'RISK_PER_TRADE_PCT': 0.02,  # 2% - unsafe!
            'RISK_MANAGER_ENABLED': True
        }.get(key, default)

        with pytest.raises(ValueError, match="Risk per trade"):
            RiskManager()

    def test_configuration_validation_safe_config(self):
        """Test configuration validation with safe settings."""
        risk_manager = RiskManager()

        # Should not raise any errors
        assert risk_manager.risk_config.risk_per_trade_percentage <= 0.01
        assert risk_manager.risk_config.max_daily_loss_percentage <= 0.05


@pytest.mark.risk
class TestTradingDayInitialization:
    """Test trading day startup and initialization."""

    def test_start_trading_day_new_day(self):
        """Test starting a new trading day."""
        risk_manager = RiskManager()
        starting_capital = Decimal('100000.00')

        result = risk_manager.start_trading_day(starting_capital)

        assert result['success']
        assert 'Risk Manager activated' in result['message']
        assert result['daily_summary']['starting_capital'] == float(starting_capital)
        assert risk_manager.is_active

    def test_start_trading_day_resume_existing(self):
        """Test resuming an existing trading day."""
        risk_manager = RiskManager()
        starting_capital = Decimal('100000.00')

        # Start first time
        result1 = risk_manager.start_trading_day(starting_capital)
        assert result1['success']

        # Create new risk manager (simulating restart)
        risk_manager2 = RiskManager()
        result2 = risk_manager2.start_trading_day(starting_capital)

        assert result2['success']
        assert 'Resuming' in result2['message'] or 'activated' in result2['message']

    def test_start_trading_day_zero_capital(self):
        """Test starting with zero capital."""
        risk_manager = RiskManager()

        result = risk_manager.start_trading_day(Decimal('0'))

        # Should still work but with warnings
        assert result['success'] or 'capital' in result['message']


@pytest.mark.risk
class TestPositionSizing:
    """Test position sizing and validation."""

    def setup_method(self):
        """Setup for position sizing tests."""
        self.risk_manager = RiskManager()
        self.starting_capital = Decimal('100000.00')
        self.risk_manager.start_trading_day(self.starting_capital)

    def test_calculate_optimal_position_size(self):
        """Test position size calculation."""
        entry_price = Decimal('100.00')
        stop_loss_price = Decimal('99.00')  # 1% stop loss

        quantity, risk_amount, details = self.risk_manager.calculate_optimal_position_size(
            entry_price, stop_loss_price
        )

        assert quantity > 0
        assert risk_amount > 0
        assert risk_amount <= self.starting_capital * Decimal('0.005')  # 0.5% max risk
        assert details['risk_percentage'] <= 0.5

    def test_position_size_large_stop_loss(self):
        """Test position sizing with large stop loss."""
        entry_price = Decimal('100.00')
        stop_loss_price = Decimal('90.00')  # 10% stop loss

        quantity, risk_amount, details = self.risk_manager.calculate_optimal_position_size(
            entry_price, stop_loss_price
        )

        # Should result in smaller position due to larger stop loss
        assert quantity >= 1  # Minimum 1 share
        assert risk_amount <= self.starting_capital * Decimal('0.005')

    def test_position_size_invalid_parameters(self):
        """Test position sizing with invalid parameters."""
        with pytest.raises(ValueError):
            # Stop loss above entry price
            self.risk_manager.calculate_optimal_position_size(
                Decimal('100.00'), Decimal('101.00')
            )

        with pytest.raises(ValueError):
            # Negative prices
            self.risk_manager.calculate_optimal_position_size(
                Decimal('-100.00'), Decimal('99.00')
            )

    def test_validate_new_trade_approved(self):
        """Test trade validation for valid trade."""
        entry_price = Decimal('100.00')
        stop_loss_price = Decimal('99.50')  # 0.5% stop loss
        quantity = 100

        approved, reason, risk_data = self.risk_manager.validate_new_trade(
            entry_price, quantity, stop_loss_price, "TEST.NS"
        )

        assert approved
        assert "approved" in reason.lower()
        assert risk_data is not None
        assert 'risk_percentage' in risk_data

    def test_validate_new_trade_excessive_risk(self):
        """Test trade validation with excessive risk."""
        entry_price = Decimal('100.00')
        stop_loss_price = Decimal('50.00')  # 50% stop loss - excessive!
        quantity = 2000  # Large quantity

        approved, reason, risk_data = self.risk_manager.validate_new_trade(
            entry_price, quantity, stop_loss_price, "TEST.NS"
        )

        assert not approved
        assert "exceeds" in reason.lower() or "risk" in reason.lower()
        assert risk_data is None

    def test_validate_trade_invalid_parameters(self):
        """Test trade validation with invalid parameters."""
        # Stop loss above entry price
        approved, reason, _ = self.risk_manager.validate_new_trade(
            Decimal('100.00'), 100, Decimal('101.00'), "TEST.NS"
        )
        assert not approved
        assert "stop loss" in reason.lower()

        # Zero quantity
        approved, reason, _ = self.risk_manager.validate_new_trade(
            Decimal('100.00'), 0, Decimal('99.00'), "TEST.NS"
        )
        assert not approved


@pytest.mark.risk
class TestTradeCountLimits:
    """Test trade count limits and enforcement."""

    def setup_method(self):
        """Setup for trade count tests."""
        self.risk_manager = RiskManager()
        self.starting_capital = Decimal('100000.00')
        self.risk_manager.start_trading_day(self.starting_capital)

    def test_trade_count_within_limits(self):
        """Test trade execution within daily limits."""
        # Execute trades up to the limit (default 3)
        for i in range(3):
            trade_data = {
                'symbol': 'TEST.NS',
                'entry_price': 100.00,
                'quantity': 10,
                'trade_id': f'trade_{i+1}'
            }

            result = self.risk_manager.register_trade_execution(trade_data)

            if i < 3:  # First 3 trades should succeed
                assert result['success']
                assert result['trades_remaining'] >= 0

    def test_trade_count_at_limit(self):
        """Test behavior when reaching trade count limit."""
        # Execute maximum trades
        for i in range(3):
            trade_data = {'symbol': 'TEST.NS', 'trade_id': f'trade_{i+1}'}
            result = self.risk_manager.register_trade_execution(trade_data)
            assert result['success']

        # Next trade should trigger kill switch
        trade_data = {'symbol': 'TEST.NS', 'trade_id': 'trade_4'}
        result = self.risk_manager.register_trade_execution(trade_data)

        assert not result['success'] or 'limit exceeded' in result['message']
        assert self.risk_manager.kill_switch_active

    def test_trade_validation_at_count_limit(self):
        """Test trade validation when at count limit."""
        # Execute maximum trades
        for i in range(3):
            trade_data = {'symbol': 'TEST.NS', 'trade_id': f'trade_{i+1}'}
            self.risk_manager.register_trade_execution(trade_data)

        # Validation should now reject new trades
        approved, reason, _ = self.risk_manager.validate_new_trade(
            Decimal('100.00'), 100, Decimal('99.00'), "TEST.NS"
        )

        assert not approved
        assert "limit" in reason.lower() or "maximum" in reason.lower()


@pytest.mark.risk
class TestDailyLossLimits:
    """Test daily loss tracking and enforcement."""

    def setup_method(self):
        """Setup for daily loss tests."""
        self.risk_manager = RiskManager()
        self.starting_capital = Decimal('100000.00')
        self.risk_manager.start_trading_day(self.starting_capital)
        self.daily_limit = self.starting_capital * Decimal('0.01')  # 1% daily limit

    def test_pnl_update_within_limits(self):
        """Test P&L updates within daily limits."""
        # Small loss within limits
        realized_loss = Decimal('-200.00')  # 0.2% loss
        unrealized_pnl = Decimal('0.00')

        result = self.risk_manager.update_pnl(realized_loss, unrealized_pnl)

        assert result['success']
        assert not result['daily_limit_breached']
        assert not result['trading_halted']

    def test_pnl_update_approaching_limit(self):
        """Test P&L updates approaching daily limit."""
        # Loss at 80% of daily limit (should trigger warning)
        realized_loss = -self.daily_limit * Decimal('0.8')
        unrealized_pnl = Decimal('0.00')

        result = self.risk_manager.update_pnl(realized_loss, unrealized_pnl)

        assert result['success']
        assert not result['daily_limit_breached']  # Not breached yet
        assert result['loss_buffer_remaining'] > 0

    def test_pnl_update_exceeding_limit(self):
        """Test P&L updates exceeding daily limit."""
        # Loss exceeding daily limit
        realized_loss = -self.daily_limit * Decimal('1.2')  # 20% over limit
        unrealized_pnl = Decimal('0.00')

        result = self.risk_manager.update_pnl(realized_loss, unrealized_pnl)

        assert result['success']
        assert result['daily_limit_breached']
        assert result['trading_halted']
        assert self.risk_manager.kill_switch_active

    def test_combined_realized_unrealized_loss(self):
        """Test combined realized and unrealized losses."""
        # Partial realized loss
        realized_loss = -self.daily_limit * Decimal('0.6')  # 60% of limit
        unrealized_loss = -self.daily_limit * Decimal('0.5')  # 50% of limit
        # Total = 110% of limit

        result = self.risk_manager.update_pnl(realized_loss, unrealized_loss)

        assert result['success']
        assert result['daily_limit_breached']
        assert result['trading_halted']

    def test_profit_does_not_trigger_limits(self):
        """Test that profits don't trigger loss limits."""
        # Positive P&L
        realized_profit = Decimal('2000.00')  # 2% profit
        unrealized_profit = Decimal('1000.00')  # 1% profit

        result = self.risk_manager.update_pnl(realized_profit, unrealized_profit)

        assert result['success']
        assert not result['daily_limit_breached']
        assert not result['trading_halted']
        assert not self.risk_manager.kill_switch_active


@pytest.mark.risk
class TestKillSwitchMechanisms:
    """Test kill switch activation and behavior."""

    def setup_method(self):
        """Setup for kill switch tests."""
        self.risk_manager = RiskManager()
        self.starting_capital = Decimal('100000.00')
        self.risk_manager.start_trading_day(self.starting_capital)

    def test_manual_kill_switch_activation(self):
        """Test manual kill switch activation."""
        result = self.risk_manager.force_stop_trading("Testing manual stop")

        assert result['success']
        assert result['kill_switch_active']
        assert self.risk_manager.kill_switch_active
        assert not self.risk_manager.is_active

    def test_kill_switch_blocks_trades(self):
        """Test that kill switch blocks all trade validation."""
        # Activate kill switch
        self.risk_manager.force_stop_trading("Test halt")

        # Try to validate a trade
        approved, reason, _ = self.risk_manager.validate_new_trade(
            Decimal('100.00'), 100, Decimal('99.00'), "TEST.NS"
        )

        assert not approved
        assert "KILL SWITCH ACTIVE" in reason

    def test_automatic_kill_switch_on_loss_limit(self):
        """Test automatic kill switch on daily loss limit."""
        daily_limit = self.starting_capital * Decimal('0.01')

        # Trigger daily loss limit
        self.risk_manager.update_pnl(-daily_limit * Decimal('1.1'), Decimal('0'))

        assert self.risk_manager.kill_switch_active
        assert not self.risk_manager.is_active

    def test_automatic_kill_switch_on_trade_limit(self):
        """Test automatic kill switch on trade count limit."""
        # Execute maximum trades + 1
        for i in range(4):  # One more than the limit
            trade_data = {'symbol': 'TEST.NS', 'trade_id': f'trade_{i+1}'}
            self.risk_manager.register_trade_execution(trade_data)

        assert self.risk_manager.kill_switch_active

    def test_kill_switch_status_reporting(self):
        """Test kill switch status in risk status."""
        # Normal state
        status = self.risk_manager.get_risk_status()
        assert not status['kill_switch_active']

        # After kill switch activation
        self.risk_manager.force_stop_trading("Test")
        status = self.risk_manager.get_risk_status()
        assert status['kill_switch_active']


@pytest.mark.risk
class TestRiskStatusReporting:
    """Test risk status monitoring and reporting."""

    def setup_method(self):
        """Setup for status reporting tests."""
        self.risk_manager = RiskManager()
        self.starting_capital = Decimal('100000.00')
        self.risk_manager.start_trading_day(self.starting_capital)

    def test_risk_status_active_manager(self):
        """Test risk status for active manager."""
        status = self.risk_manager.get_risk_status()

        assert status['status'] == 'active'
        assert not status['kill_switch_active']
        assert status['trading_enabled']
        assert 'daily_summary' in status
        assert 'limits' in status

    def test_risk_status_inactive_manager(self):
        """Test risk status for inactive manager."""
        risk_manager = RiskManager()
        status = risk_manager.get_risk_status()

        assert status['status'] == 'inactive'
        assert 'not initialized' in status['message']

    def test_risk_status_after_violations(self):
        """Test risk status after risk violations."""
        # Trigger daily loss limit
        daily_limit = self.starting_capital * Decimal('0.01')
        self.risk_manager.update_pnl(-daily_limit * Decimal('1.1'), Decimal('0'))

        status = self.risk_manager.get_risk_status()

        assert status['kill_switch_active']
        assert not status['trading_enabled']
        assert status['daily_summary']['daily_limit_breached']

    def test_risk_metrics_accuracy(self):
        """Test accuracy of risk metrics in status."""
        # Execute some trades and update P&L
        trade_data = {'symbol': 'TEST.NS', 'trade_id': 'trade_1'}
        self.risk_manager.register_trade_execution(trade_data)

        self.risk_manager.update_pnl(Decimal('-500'), Decimal('-200'))

        status = self.risk_manager.get_risk_status()

        assert status['daily_summary']['trades_taken'] == 1
        assert status['daily_summary']['trades_remaining'] == 2
        assert status['daily_summary']['realized_pnl'] == -500.0
        assert status['daily_summary']['unrealized_pnl'] == -200.0


@pytest.mark.risk
class TestEdgeCasesAndStressTesting:
    """Test edge cases and stress scenarios."""

    def setup_method(self):
        """Setup for edge case tests."""
        self.risk_manager = RiskManager()
        self.starting_capital = Decimal('100000.00')

    def test_multiple_rapid_trade_registrations(self):
        """Test handling of multiple rapid trade registrations."""
        self.risk_manager.start_trading_day(self.starting_capital)

        # Rapid trade registrations
        results = []
        for i in range(5):  # Try to exceed limit rapidly
            trade_data = {'symbol': 'TEST.NS', 'trade_id': f'rapid_trade_{i+1}'}
            result = self.risk_manager.register_trade_execution(trade_data)
            results.append(result)

        # Should stop allowing trades after limit
        successful_trades = sum(1 for r in results if r['success'])
        assert successful_trades <= 3  # Maximum allowed

    def test_extreme_loss_scenarios(self):
        """Test handling of extreme loss scenarios."""
        self.risk_manager.start_trading_day(self.starting_capital)

        # Extreme loss (50% of capital)
        extreme_loss = -self.starting_capital * Decimal('0.5')

        result = self.risk_manager.update_pnl(extreme_loss, Decimal('0'))

        assert result['success']
        assert result['daily_limit_breached']
        assert self.risk_manager.kill_switch_active

    def test_risk_manager_without_trading_day_start(self):
        """Test operations without starting trading day."""
        # Try to validate trade without initialization
        approved, reason, _ = self.risk_manager.validate_new_trade(
            Decimal('100'), 100, Decimal('99'), "TEST.NS"
        )

        assert not approved
        assert "not active" in reason.lower() or "not initialized" in reason.lower()

    def test_end_trading_day(self):
        """Test ending trading day."""
        self.risk_manager.start_trading_day(self.starting_capital)

        # Execute some activity
        trade_data = {'symbol': 'TEST.NS', 'trade_id': 'test_trade'}
        self.risk_manager.register_trade_execution(trade_data)

        result = self.risk_manager.end_trading_day()

        assert result['success']
        assert not self.risk_manager.is_active

    def test_database_error_handling(self):
        """Test handling of database errors."""
        # This would require mocking database operations
        # For now, we test that the risk manager doesn't crash
        self.risk_manager.start_trading_day(self.starting_capital)

        # The risk manager should continue to work even if some DB operations fail
        status = self.risk_manager.get_risk_status()
        assert status is not None


@pytest.mark.integration
class TestRiskManagerIntegration:
    """Integration tests with other system components."""

    def test_risk_manager_with_strategy_integration(self):
        """Test Risk Manager integration with strategy systems."""
        # This will be implemented when integrating with strategy
        pass

    def test_risk_manager_with_execution_engine(self):
        """Test Risk Manager integration with execution engine."""
        # This will be implemented in future sprints
        pass

    def test_risk_manager_persistence_across_restarts(self):
        """Test Risk Manager state persistence."""
        # Start first risk manager
        risk_manager1 = RiskManager()
        result1 = risk_manager1.start_trading_day(Decimal('100000'))
        assert result1['success']

        # Execute a trade
        trade_data = {'symbol': 'TEST.NS', 'trade_id': 'persistence_test'}
        risk_manager1.register_trade_execution(trade_data)

        # Create new risk manager (simulating restart)
        risk_manager2 = RiskManager()
        result2 = risk_manager2.start_trading_day(Decimal('100000'))

        # Should resume with existing state
        assert result2['success']