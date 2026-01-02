"""
Pytest configuration and shared fixtures.

Provides common test fixtures for:
- Database setup/teardown
- Mock data generation
- Test environment configuration
"""

import os
import tempfile
from datetime import datetime, timedelta
from decimal import Decimal

import pandas as pd
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from core.database import DatabaseManager
from core.models.base import Base
from core.models.market_data import MarketData
from core.models.trading import Position, Order
from core.models.risk_management import DailyRiskSummary
from core.models.system import SystemConfig


@pytest.fixture(scope="session")
def test_database_url():
    """Create a temporary SQLite database for testing."""
    temp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    temp_db.close()
    db_url = f"sqlite:///{temp_db.name}"
    yield db_url
    # Cleanup
    os.unlink(temp_db.name)


@pytest.fixture(scope="function")
def db_session(test_database_url):
    """
    Create a fresh database session for each test.

    This ensures test isolation - each test gets a clean database.
    """
    # Create engine and tables
    engine = create_engine(test_database_url)
    Base.metadata.create_all(engine)

    # Create session
    SessionLocal = sessionmaker(bind=engine)
    session = SessionLocal()

    # Insert default system configuration for tests
    default_configs = [
        SystemConfig(
            config_key="RISK_PER_TRADE_PCT",
            config_value="0.005",
            config_type="DECIMAL",
            description="Test risk per trade"
        ),
        SystemConfig(
            config_key="MAX_DAILY_LOSS_PCT",
            config_value="0.01",
            config_type="DECIMAL",
            description="Test daily loss limit"
        ),
        SystemConfig(
            config_key="MAX_TRADES_PER_DAY",
            config_value="3",
            config_type="INTEGER",
            description="Test max trades per day"
        ),
    ]

    for config in default_configs:
        session.add(config)
    session.commit()

    yield session

    session.close()
    Base.metadata.drop_all(engine)


@pytest.fixture
def sample_market_data():
    """Generate sample market data for testing."""
    base_time = datetime(2024, 1, 15, 9, 30)  # 9:30 AM
    data = []

    base_price = Decimal("1000.00")

    for i in range(10):  # 10 candles of 5-minute data
        timestamp = base_time + timedelta(minutes=5 * i)

        # Create realistic OHLCV data
        open_price = base_price + Decimal(str(i * 2))
        high_price = open_price + Decimal("5.00")
        low_price = open_price - Decimal("3.00")
        close_price = open_price + Decimal("2.00")
        volume = 10000 + i * 1000

        data.append({
            'timestamp': timestamp,
            'symbol': 'TEST.NS',
            'timeframe': '5m',
            'open': open_price,
            'high': high_price,
            'low': low_price,
            'close': close_price,
            'volume': volume
        })

    return pd.DataFrame(data)


@pytest.fixture
def test_symbols():
    """Get list of symbols for comprehensive testing."""
    return [
        'NIFTY50',      # Index for market overview
        'RELIANCE',     # Large cap
        'TCS',          # IT sector
        'HDFCBANK',     # Banking sector
        'INFY'          # IT sector
    ]


@pytest.fixture
def multi_symbol_market_data(test_symbols):
    """Generate sample market data for multiple symbols."""
    base_time = datetime(2024, 1, 15, 9, 30)  # 9:30 AM
    all_data = []

    # Different base prices for different symbols
    base_prices = {
        'NIFTY50': Decimal("18000.00"),    # Index level
        'RELIANCE': Decimal("2500.00"),     # High-priced stock
        'TCS': Decimal("3500.00"),          # High-priced stock
        'HDFCBANK': Decimal("1500.00"),     # Mid-priced stock
        'INFY': Decimal("1400.00")          # Mid-priced stock
    }

    for symbol in test_symbols:
        base_price = base_prices.get(symbol, Decimal("1000.00"))

        for i in range(10):  # 10 candles of 5-minute data per symbol
            timestamp = base_time + timedelta(minutes=5 * i)

            # Create realistic OHLCV data with different volatility per symbol
            price_variation = Decimal(str(i * 2))
            if symbol == 'NIFTY50':
                price_variation = Decimal(str(i * 50))  # Index moves more
            elif symbol in ['RELIANCE', 'TCS']:
                price_variation = Decimal(str(i * 5))   # Large caps less volatile

            open_price = base_price + price_variation
            high_price = open_price + Decimal("5.00")
            low_price = open_price - Decimal("3.00")
            close_price = open_price + Decimal("2.00")
            volume = 10000 + i * 1000

            all_data.append({
                'timestamp': timestamp,
                'symbol': symbol,
                'timeframe': '5m',
                'open': open_price,
                'high': high_price,
                'low': low_price,
                'close': close_price,
                'volume': volume
            })

    return pd.DataFrame(all_data)


@pytest.fixture
def sample_market_data_invalid():
    """Generate invalid market data for testing validation."""
    base_time = datetime(2024, 1, 15, 9, 30)

    return pd.DataFrame([
        {
            'timestamp': base_time,
            'symbol': 'INVALID.NS',
            'timeframe': '5m',
            'open': Decimal("100.00"),
            'high': Decimal("95.00"),  # Invalid: high < open
            'low': Decimal("90.00"),
            'close': Decimal("98.00"),
            'volume': 5000
        },
        {
            'timestamp': base_time + timedelta(minutes=5),
            'symbol': 'INVALID.NS',
            'timeframe': '5m',
            'open': Decimal("-10.00"),  # Invalid: negative price
            'high': Decimal("105.00"),
            'low': Decimal("95.00"),
            'close': Decimal("100.00"),
            'volume': -1000  # Invalid: negative volume
        }
    ])


@pytest.fixture
def sample_position(db_session):
    """Create a sample position for testing."""
    position = Position(
        symbol="TEST.NS",
        side="BUY",
        quantity=100,
        entry_price=Decimal("1000.00"),
        stop_loss_price=Decimal("995.00"),
        target_price=Decimal("1010.00"),
        max_loss_amount=Decimal("500.00"),
        position_size_pct=Decimal("0.005"),
        strategy_name="VWAP_MEAN_REVERSION",
        entry_signal_reason="Price below VWAP by 1.2%",
        opened_at=datetime.now()
    )

    db_session.add(position)
    db_session.commit()
    db_session.refresh(position)

    return position


@pytest.fixture
def sample_order(db_session, sample_position):
    """Create a sample order for testing."""
    order = Order(
        position_id=sample_position.id,
        broker_order_id="TEST_ORDER_001",
        client_order_id="CLIENT_TEST_001",
        symbol="TEST.NS",
        side="BUY",
        order_type="MARKET",
        quantity=100,
        strategy_signal="ENTRY_LONG",
        execution_reason="VWAP mean reversion signal"
    )

    db_session.add(order)
    db_session.commit()
    db_session.refresh(order)

    return order


@pytest.fixture
def daily_risk_summary(db_session):
    """Create a daily risk summary for testing."""
    risk_summary = DailyRiskSummary(
        trading_date=datetime.now().date(),
        capital_at_start=Decimal("100000.00"),
        current_capital=Decimal("100000.00"),
        daily_loss_limit=Decimal("1000.00"),  # 1% of 100k
        max_position_size=Decimal("500.00"),   # 0.5% of 100k
        trades_taken=0,
        max_trades_allowed=3,
        trading_enabled=True,
        last_updated=datetime.now()
    )

    db_session.add(risk_summary)
    db_session.commit()
    db_session.refresh(risk_summary)

    return risk_summary


@pytest.fixture
def mock_yahoo_data():
    """Mock successful Yahoo Finance data response."""
    base_time = datetime(2024, 1, 15, 9, 30)

    return pd.DataFrame({
        'timestamp': [base_time + timedelta(minutes=5*i) for i in range(5)],
        'open': [1000.0 + i for i in range(5)],
        'high': [1005.0 + i for i in range(5)],
        'low': [995.0 + i for i in range(5)],
        'close': [1002.0 + i for i in range(5)],
        'volume': [10000 + i*1000 for i in range(5)],
        'symbol': ['TEST.NS'] * 5,
        'timeframe': ['5m'] * 5
    })


@pytest.fixture
def test_config():
    """Test configuration dictionary."""
    return {
        'risk_per_trade_pct': 0.005,
        'max_daily_loss_pct': 0.01,
        'max_trades_per_day': 3,
        'trading_start_time': '09:30:00',
        'trading_end_time': '15:30:00',
        'slippage_pct': 0.0005,
        'brokerage_per_order': 20.0
    }


# Test utilities
class TestDataHelper:
    """Helper class for generating test data."""

    @staticmethod
    def create_market_data_records(session, symbol: str, count: int = 10):
        """Create market data records in database."""
        base_time = datetime(2024, 1, 15, 9, 30)
        base_price = Decimal("1000.00")

        records = []
        for i in range(count):
            record = MarketData(
                symbol=symbol,
                timestamp=base_time + timedelta(minutes=5 * i),
                timeframe='5m',
                open=base_price + Decimal(str(i)),
                high=base_price + Decimal(str(i + 5)),
                low=base_price + Decimal(str(i - 3)),
                close=base_price + Decimal(str(i + 2)),
                volume=10000 + i * 1000
            )
            records.append(record)
            session.add(record)

        session.commit()
        return records

    @staticmethod
    def create_valid_ohlcv_row(
        timestamp: datetime,
        symbol: str = "TEST.NS",
        base_price: float = 1000.0
    ) -> dict:
        """Create a valid OHLCV data row."""
        return {
            'timestamp': timestamp,
            'symbol': symbol,
            'timeframe': '5m',
            'open': base_price,
            'high': base_price + 5.0,
            'low': base_price - 3.0,
            'close': base_price + 2.0,
            'volume': 10000
        }


# Pytest configuration
def pytest_configure(config):
    """Configure pytest with custom markers."""
    config.addinivalue_line(
        "markers", "integration: mark test as integration test"
    )
    config.addinivalue_line(
        "markers", "slow: mark test as slow running"
    )
    config.addinivalue_line(
        "markers", "risk: mark test as risk management related"
    )
    config.addinivalue_line(
        "markers", "market_data: mark test as market data related"
    )


# Environment setup for tests
@pytest.fixture(autouse=True)
def setup_test_environment():
    """Setup test environment variables."""
    # Set test database URL
    os.environ['DATABASE_URL'] = 'sqlite:///:memory:'

    # Disable external API calls during testing
    os.environ['DISABLE_EXTERNAL_APIS'] = 'true'

    yield

    # Cleanup environment variables
    for key in ['DATABASE_URL', 'DISABLE_EXTERNAL_APIS']:
        if key in os.environ:
            del os.environ[key]