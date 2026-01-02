"""
Test cases for market data service and validation.

Tests data fetching, validation, storage, and quality checks.
"""

from datetime import datetime, timedelta
from decimal import Decimal
from unittest.mock import Mock, patch

import pandas as pd
import pytest

from core.market_data.data_provider import YahooDataProvider
from core.market_data.data_validator import DataValidator
from core.market_data.market_data_service import MarketDataService
from core.models.market_data import MarketData


@pytest.mark.market_data
class TestDataValidator:
    """Test data validation functionality."""

    def test_validate_valid_ohlcv_row(self):
        """Test validation of valid OHLCV data."""
        valid_row = pd.Series({
            'open': 1000.0,
            'high': 1005.0,
            'low': 995.0,
            'close': 1002.0,
            'volume': 10000
        })

        is_valid, errors = DataValidator.validate_ohlcv_row(valid_row)
        assert is_valid
        assert len(errors) == 0

    def test_validate_invalid_ohlcv_row(self):
        """Test validation of invalid OHLCV data."""
        # High lower than open/close
        invalid_row = pd.Series({
            'open': 1000.0,
            'high': 995.0,  # Invalid: high < open
            'low': 990.0,
            'close': 998.0,
            'volume': 10000
        })

        is_valid, errors = DataValidator.validate_ohlcv_row(invalid_row)
        assert not is_valid
        assert "High" in str(errors)
        assert "cannot be lower" in str(errors)

    def test_validate_negative_values(self):
        """Test validation of negative values."""
        negative_row = pd.Series({
            'open': -100.0,  # Invalid: negative price
            'high': 105.0,
            'low': 95.0,
            'close': 100.0,
            'volume': -1000  # Invalid: negative volume
        })

        is_valid, errors = DataValidator.validate_ohlcv_row(negative_row)
        assert not is_valid
        assert any("positive" in error for error in errors)
        assert any("negative" in error for error in errors)

    def test_validate_extreme_price_movements(self):
        """Test validation of extreme price movements."""
        extreme_row = pd.Series({
            'open': 100.0,
            'high': 150.0,
            'low': 80.0,
            'close': 140.0,  # 40% movement
            'volume': 10000
        })

        is_valid, errors = DataValidator.validate_ohlcv_row(extreme_row)
        assert not is_valid
        assert any("Extreme price movement" in error for error in errors)

    def test_validate_dataframe_cleaning(self, sample_market_data_invalid):
        """Test DataFrame validation and cleaning."""
        cleaned_df, report = DataValidator.validate_dataframe(sample_market_data_invalid)

        assert report['total_rows'] == 2
        assert report['valid_rows'] == 0  # Both rows are invalid
        assert report['invalid_rows'] == 2
        assert not report['validation_passed']
        assert len(cleaned_df) == 0  # No valid rows remain

    def test_validate_symbol_data_quality(self, sample_market_data):
        """Test symbol-specific data quality validation."""
        report = DataValidator.validate_symbol_data(sample_market_data, "TEST.NS")

        assert report['symbol'] == "TEST.NS"
        assert report['data_quality'] in ['GOOD', 'POOR', 'STALE']
        assert isinstance(report['warnings'], list)
        assert isinstance(report['recommendations'], list)

    def test_validate_empty_dataframe(self):
        """Test validation of empty DataFrame."""
        empty_df = pd.DataFrame()
        cleaned_df, report = DataValidator.validate_dataframe(empty_df)

        assert report['total_rows'] == 0
        assert not report['validation_passed']
        assert 'DataFrame is empty' in report['errors']


@pytest.mark.market_data
class TestYahooDataProvider:
    """Test Yahoo Finance data provider."""

    def test_get_nse_symbol_conversion(self):
        """Test NSE symbol format conversion."""
        provider = YahooDataProvider()

        assert provider.get_nse_symbol("RELIANCE") == "RELIANCE.NS"
        assert provider.get_nse_symbol("RELIANCE.NS") == "RELIANCE.NS"

    def test_popular_nse_stocks_list(self):
        """Test popular NSE stocks list."""
        provider = YahooDataProvider()
        stocks = provider.get_popular_nse_stocks()

        assert isinstance(stocks, list)
        assert len(stocks) > 0
        assert all(stock.endswith('.NS') for stock in stocks)
        assert 'RELIANCE.NS' in stocks
        assert 'TCS.NS' in stocks

    @patch('yfinance.Ticker')
    def test_validate_symbol_success(self, mock_ticker):
        """Test successful symbol validation."""
        mock_ticker.return_value.info = {'symbol': 'RELIANCE.NS', 'shortName': 'Reliance Industries'}

        provider = YahooDataProvider()
        is_valid = provider.validate_symbol("RELIANCE.NS")

        assert is_valid

    @patch('yfinance.Ticker')
    def test_validate_symbol_failure(self, mock_ticker):
        """Test failed symbol validation."""
        mock_ticker.return_value.info = {}

        provider = YahooDataProvider()
        is_valid = provider.validate_symbol("INVALID.NS")

        assert not is_valid

    @patch('yfinance.Ticker')
    def test_get_current_price_success(self, mock_ticker):
        """Test successful current price retrieval."""
        mock_ticker.return_value.info = {'currentPrice': 2500.50}

        provider = YahooDataProvider()
        price = provider.get_current_price("RELIANCE.NS")

        assert price == 2500.50

    @patch('yfinance.Ticker')
    def test_get_current_price_fallback(self, mock_ticker):
        """Test current price retrieval with fallback fields."""
        mock_ticker.return_value.info = {'regularMarketPrice': 2500.50}

        provider = YahooDataProvider()
        price = provider.get_current_price("RELIANCE.NS")

        assert price == 2500.50

    def test_market_hours_validation(self):
        """Test market hours validation logic."""
        provider = YahooDataProvider()

        # Note: This test might fail based on current time
        # In a real implementation, you'd mock the datetime
        is_open = provider.is_market_open()
        assert isinstance(is_open, bool)


@pytest.mark.market_data
class TestMarketDataService:
    """Test market data service functionality."""

    def test_service_initialization(self):
        """Test market data service initialization."""
        service = MarketDataService()
        assert service.data_provider is not None
        assert service.validator is not None

    @patch.object(YahooDataProvider, 'get_historical_data')
    def test_fetch_and_store_data_success(self, mock_get_data, db_session, mock_yahoo_data):
        """Test successful data fetching and storage."""
        mock_get_data.return_value = mock_yahoo_data

        service = MarketDataService()

        # Patch database manager to use our test session
        with patch('core.market_data.market_data_service.db_manager') as mock_db:
            mock_db.get_session.return_value.__enter__.return_value = db_session
            mock_db.get_session.return_value.__exit__.return_value = None

            result = service.fetch_and_store_historical_data(
                symbol="TEST.NS",
                start_date=datetime(2024, 1, 15),
                end_date=datetime(2024, 1, 16),
                interval="5m"
            )

        assert result['success']
        assert result['rows_fetched'] == 5
        assert result['rows_stored'] > 0
        assert len(result['errors']) == 0

    @patch.object(YahooDataProvider, 'get_historical_data')
    def test_fetch_data_validation_failure(self, mock_get_data, sample_market_data_invalid):
        """Test data fetching with validation failure."""
        mock_get_data.return_value = sample_market_data_invalid

        service = MarketDataService()
        result = service.fetch_and_store_historical_data(
            symbol="INVALID.NS",
            start_date=datetime(2024, 1, 15),
            end_date=datetime(2024, 1, 16),
            interval="5m",
            validate=True
        )

        assert not result['success']
        assert 'Data validation failed' in result['errors']
        assert result['validation_report'] is not None

    def test_get_data_from_database(self, db_session):
        """Test retrieving data from database."""
        # Create test data in database
        test_data = [
            MarketData(
                symbol="TEST.NS",
                timestamp=datetime(2024, 1, 15, 9, 30),
                timeframe="5m",
                open=Decimal("1000.00"),
                high=Decimal("1005.00"),
                low=Decimal("995.00"),
                close=Decimal("1002.00"),
                volume=10000
            ),
            MarketData(
                symbol="TEST.NS",
                timestamp=datetime(2024, 1, 15, 9, 35),
                timeframe="5m",
                open=Decimal("1002.00"),
                high=Decimal("1007.00"),
                low=Decimal("997.00"),
                close=Decimal("1004.00"),
                volume=11000
            )
        ]

        for data in test_data:
            db_session.add(data)
        db_session.commit()

        service = MarketDataService()

        # Patch database manager
        with patch('core.market_data.market_data_service.db_manager') as mock_db:
            mock_db.get_session.return_value.__enter__.return_value = db_session
            mock_db.get_session.return_value.__exit__.return_value = None

            df = service._get_data_from_database(
                symbol="TEST.NS",
                start_date=datetime(2024, 1, 15, 9, 0),
                end_date=datetime(2024, 1, 15, 10, 0),
                interval="5m"
            )

        assert not df.empty
        assert len(df) == 2
        assert df.iloc[0]['symbol'] == "TEST.NS"
        assert df.iloc[0]['open'] == 1000.0

    def test_get_data_quality_report(self):
        """Test data quality report generation."""
        service = MarketDataService()

        # Mock get_historical_data to return sample data
        with patch.object(service, 'get_historical_data') as mock_get_data:
            mock_get_data.return_value = pd.DataFrame({
                'timestamp': [datetime.now()],
                'open': [1000.0],
                'high': [1005.0],
                'low': [995.0],
                'close': [1002.0],
                'volume': [10000]
            })

            report = service.get_data_quality_report("TEST.NS", days_back=7)

        assert report['symbol'] == "TEST.NS"
        assert 'data_quality' in report
        assert isinstance(report['warnings'], list)
        assert isinstance(report['recommendations'], list)

    def test_get_database_stats_empty(self, db_session):
        """Test database statistics with empty database."""
        service = MarketDataService()

        with patch('core.market_data.market_data_service.db_manager') as mock_db:
            mock_db.get_session.return_value.__enter__.return_value = db_session
            mock_db.get_session.return_value.__exit__.return_value = None

            stats = service.get_database_stats()

        assert stats['total_records'] == 0
        assert stats['unique_symbols'] == 0
        assert stats['oldest_data'] is None
        assert stats['newest_data'] is None

    def test_get_database_stats_with_data(self, db_session):
        """Test database statistics with data."""
        # Add sample data
        sample_data = MarketData(
            symbol="TEST.NS",
            timestamp=datetime(2024, 1, 15, 9, 30),
            timeframe="5m",
            open=Decimal("1000.00"),
            high=Decimal("1005.00"),
            low=Decimal("995.00"),
            close=Decimal("1002.00"),
            volume=10000
        )

        db_session.add(sample_data)
        db_session.commit()

        service = MarketDataService()

        with patch('core.market_data.market_data_service.db_manager') as mock_db:
            mock_db.get_session.return_value.__enter__.return_value = db_session
            mock_db.get_session.return_value.__exit__.return_value = None

            stats = service.get_database_stats()

        assert stats['total_records'] == 1
        assert stats['unique_symbols'] == 1
        assert stats['oldest_data'] is not None
        assert stats['newest_data'] is not None
        assert '5m' in stats['timeframe_counts']


@pytest.mark.integration
class TestMarketDataIntegration:
    """Integration tests for market data components."""

    def test_end_to_end_data_flow(self, db_session):
        """Test complete data flow from fetching to storage."""
        service = MarketDataService()

        # Mock the data provider to return known data
        mock_data = pd.DataFrame({
            'timestamp': [datetime(2024, 1, 15, 9, 30)],
            'open': [1000.0],
            'high': [1005.0],
            'low': [995.0],
            'close': [1002.0],
            'volume': [10000],
            'symbol': ['TEST.NS'],
            'timeframe': ['5m']
        })

        with patch.object(service.data_provider, 'get_historical_data', return_value=mock_data):
            with patch('core.market_data.market_data_service.db_manager') as mock_db:
                mock_db.get_session.return_value.__enter__.return_value = db_session
                mock_db.get_session.return_value.__exit__.return_value = None

                # Fetch and store data
                result = service.fetch_and_store_historical_data(
                    symbol="TEST.NS",
                    start_date=datetime(2024, 1, 15),
                    end_date=datetime(2024, 1, 16)
                )

                assert result['success']

                # Verify data was stored
                stored_data = db_session.query(MarketData).filter_by(symbol="TEST.NS").all()
                assert len(stored_data) == 1
                assert stored_data[0].open == Decimal("1000.00")

                # Retrieve data back
                retrieved_df = service._get_data_from_database(
                    symbol="TEST.NS",
                    start_date=datetime(2024, 1, 15),
                    end_date=datetime(2024, 1, 16),
                    interval="5m"
                )

                assert not retrieved_df.empty
                assert len(retrieved_df) == 1
                assert retrieved_df.iloc[0]['open'] == 1000.0