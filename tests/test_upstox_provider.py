"""
Tests for Upstox Data Provider.
"""
import pytest
from unittest.mock import Mock, patch, MagicMock
from datetime import datetime
import pandas as pd

from core.market_data.upstox_provider import UpstoxDataProvider

class TestUpstoxDataProvider:
    
    @pytest.fixture
    def mock_env(self):
        with patch('os.getenv') as mock_getenv:
            mock_getenv.return_value = 'test_access_token'
            yield mock_getenv

    @pytest.fixture
    def upstox_provider(self, mock_env):
        with patch('upstox_client.ApiClient'), \
             patch('upstox_client.HistoryApi'), \
             patch('upstox_client.MarketQuoteApi'):
            return UpstoxDataProvider()

    def test_initialization(self, mock_env):
        """Test initialization with token."""
        mock_env.return_value = 'test_token'
        
        with patch('upstox_client.ApiClient') as mock_client:
             provider = UpstoxDataProvider()
             assert provider.access_token == 'test_token'
             assert provider.provider_name == 'Upstox API'
             mock_client.assert_called()

    def test_get_historical_data_success(self, upstox_provider):
        """Test successful historical data fetch."""
        # Mock API response
        mock_response = Mock()
        mock_response.status = "success"
        mock_response.data.candles = [
            ["2023-11-20T09:15:00+05:30", 100, 105, 95, 102, 1000, 0],
            ["2023-11-20T09:30:00+05:30", 102, 108, 101, 107, 1500, 0]
        ]
        upstox_provider.history_api.get_historical_candle_data1.return_value = mock_response

        df = upstox_provider.get_historical_data(
            symbol="RELIANCE",
            start_date=datetime(2023, 11, 20),
            end_date=datetime(2023, 11, 21),
            interval="30m"
        )

        assert not df.empty
        assert len(df) == 2
        assert 'timestamp' in df.columns
        assert df.iloc[0]['open'] == 100.0
        assert df.iloc[1]['close'] == 107.0
        assert df.iloc[0]['symbol'] == 'RELIANCE'
        
        # Verify instrument resolution
        # RELIANCE -> NSE_EQ|INE002A01018 based on our map
        upstox_provider.history_api.get_historical_candle_data1.assert_called_with(
            instrument_key='NSE_EQ|INE002A01018',
            interval='30minute',
            to_date='2023-11-21',
            from_date='2023-11-20',
            api_version='2.0'
        )

    def test_get_current_price_success(self, upstox_provider):
        """Test fetching current price."""
        # Mock API response
        mock_response = Mock()
        mock_response.status = "success"
        mock_quote = Mock()
        mock_quote.last_price = 2450.50
        mock_quote.volume = 100000
        mock_quote.last_trade_time = "1700451900000"  # Valid timestamp in millis
        
        # Structure: response.data is dict {instrument_key: quote_obj}
        mock_response.data = {'NSE_EQ|INE002A01018': mock_quote}
        
        upstox_provider.market_quote_api.get_full_market_quote.return_value = mock_response

        price = upstox_provider.get_current_price("RELIANCE")
        
        assert price == 2450.50
        upstox_provider.market_quote_api.get_full_market_quote.assert_called()

    def test_instrument_resolution(self, upstox_provider):
        """Test symbol to instrument key mapping."""
        # Known equity symbols
        assert upstox_provider._resolve_instrument_key("RELIANCE") == "NSE_EQ|INE002A01018"
        assert upstox_provider._resolve_instrument_key("RELIANCE.NS") == "NSE_EQ|INE002A01018"
        assert upstox_provider._resolve_instrument_key("TCS") == "NSE_EQ|INE467B01029"
        assert upstox_provider._resolve_instrument_key("HDFCBANK") == "NSE_EQ|INE040A01034"

        # Index symbol
        assert upstox_provider._resolve_instrument_key("NIFTY50") == "NSE_INDEX|Nifty 50"

        # Unknown symbol - falls back to NSE_EQ|{SYMBOL}
        assert upstox_provider._resolve_instrument_key("UNKNOWN") == "NSE_EQ|UNKNOWN"

        # Direct key
        assert upstox_provider._resolve_instrument_key("NSE_EQ|12345") == "NSE_EQ|12345"

    def test_nifty50_historical_data(self, upstox_provider):
        """Test NIFTY50 index historical data fetch."""
        # Mock API response for NIFTY50
        mock_response = Mock()
        mock_response.status = "success"
        mock_response.data.candles = [
            ["2023-11-20T09:15:00+05:30", 18000, 18100, 17950, 18050, 0, 0],
            ["2023-11-20T09:30:00+05:30", 18050, 18150, 18000, 18120, 0, 0]
        ]
        upstox_provider.history_api.get_historical_candle_data1.return_value = mock_response

        df = upstox_provider.get_historical_data(
            symbol="NIFTY50",
            start_date=datetime(2023, 11, 20),
            end_date=datetime(2023, 11, 21),
            interval="30m"
        )

        assert not df.empty
        assert len(df) == 2
        assert df.iloc[0]['symbol'] == 'NIFTY50'
        assert df.iloc[0]['open'] == 18000.0
        assert df.iloc[1]['close'] == 18120.0

        # Verify correct instrument key for NIFTY50
        upstox_provider.history_api.get_historical_candle_data1.assert_called_with(
            instrument_key='NSE_INDEX|Nifty 50',
            interval='30minute',
            to_date='2023-11-21',
            from_date='2023-11-20',
            api_version='2.0'
        )

    def test_get_popular_nse_stocks(self, upstox_provider):
        """Test getting list of popular NSE stocks."""
        symbols = upstox_provider.get_popular_nse_stocks()

        assert isinstance(symbols, list)
        assert len(symbols) > 0
        assert 'NIFTY50' in symbols
        assert 'RELIANCE' in symbols
        assert 'TCS' in symbols
        assert 'HDFCBANK' in symbols

        # Verify all symbols can be resolved
        for symbol in symbols:
            instrument_key = upstox_provider._resolve_instrument_key(symbol)
            assert instrument_key is not None
            assert '|' in instrument_key  # Should have exchange|instrument format

    def test_multiple_symbols_resolution(self, upstox_provider):
        """Test resolution of multiple symbols for comprehensive testing."""
        test_symbols = ['NIFTY50', 'RELIANCE', 'TCS', 'HDFCBANK', 'INFY']

        expected_mappings = {
            'NIFTY50': 'NSE_INDEX|Nifty 50',
            'RELIANCE': 'NSE_EQ|INE002A01018',
            'TCS': 'NSE_EQ|INE467B01029',
            'HDFCBANK': 'NSE_EQ|INE040A01034',
            'INFY': 'NSE_EQ|INE009A01021'
        }

        for symbol, expected_key in expected_mappings.items():
            actual_key = upstox_provider._resolve_instrument_key(symbol)
            assert actual_key == expected_key, f"Symbol {symbol} mapping failed"
