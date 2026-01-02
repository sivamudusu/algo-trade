"""
Data provider interfaces and implementations for market data fetching.

Provides abstracted interface for different data sources:
- Yahoo Finance (free, for development and backtesting)
- Alpha Vantage (API key required)
- Future: Real-time NSE data providers
"""

import os
from abc import ABC, abstractmethod
from datetime import datetime, timedelta
from typing import List, Optional

import pandas as pd
import yfinance as yf


class DataProvider(ABC):
    """Abstract base class for market data providers."""

    @abstractmethod
    def get_historical_data(
        self,
        symbol: str,
        start_date: datetime,
        end_date: datetime,
        interval: str = "5m",
    ) -> pd.DataFrame:
        """
        Fetch historical OHLCV data for a symbol.

        Args:
            symbol: Stock symbol (e.g., 'RELIANCE.NS' for NSE)
            start_date: Start date for data
            end_date: End date for data
            interval: Data interval ('1m', '5m', '1h', '1d')

        Returns:
            pd.DataFrame: OHLCV data with datetime index
        """
        pass

    @abstractmethod
    def is_market_open(self) -> bool:
        """Check if market is currently open for trading."""
        pass

    @abstractmethod
    def get_current_price(self, symbol: str) -> Optional[float]:
        """Get current market price for a symbol."""
        pass

    @abstractmethod
    def get_current_quote(self, symbol: str) -> Optional[dict]:
        """
        Get current market quote (price, volume, etc.) for a symbol.
        
        Returns:
            dict: {'price': float, 'volume': int, 'timestamp': datetime}
        """
        pass

    @abstractmethod
    def validate_symbol(self, symbol: str) -> bool:
        """Validate if symbol is tradeable."""
        pass


class YahooDataProvider(DataProvider):
    """
    Yahoo Finance data provider.

    Free data source suitable for backtesting and development.
    For NSE stocks, use '.NS' suffix (e.g., 'RELIANCE.NS').
    """

    def __init__(self):
        """Initialize Yahoo Finance provider."""
        self.provider_name = "Yahoo Finance"

    def get_historical_data(
        self,
        symbol: str,
        start_date: datetime,
        end_date: datetime,
        interval: str = "5m",
    ) -> pd.DataFrame:
        """
        Fetch historical data from Yahoo Finance.

        Args:
            symbol: Yahoo symbol format (e.g., 'RELIANCE.NS')
            start_date: Start date
            end_date: End date
            interval: '1m', '2m', '5m', '15m', '30m', '60m', '90m', '1h', '1d', '5d', '1wk', '1mo', '3mo'

        Returns:
            pd.DataFrame: Normalized OHLCV data
        """
        try:
            # Map our intervals to Yahoo's intervals
            interval_mapping = {
                "5m": "5m",
                "1m": "1m",
                "15m": "15m",
                "1h": "1h",
                "1d": "1d",
            }

            yahoo_interval = interval_mapping.get(interval, "5m")

            # For intraday data, Yahoo has limitations
            if yahoo_interval in ["1m", "2m", "5m", "15m", "30m", "60m", "90m"]:
                # Yahoo only provides last 30 days of intraday data for free accounts
                max_days_back = 30
                if (end_date - start_date).days > max_days_back:
                    start_date = end_date - timedelta(days=max_days_back)
                    print(f"⚠️  Yahoo Finance intraday data limited to last {max_days_back} days")

            ticker = yf.Ticker(symbol)
            data = ticker.history(
                start=start_date,
                end=end_date,
                interval=yahoo_interval,
                auto_adjust=True,
                prepost=False
            )

            if data.empty:
                print(f"❌ No data found for {symbol}")
                return pd.DataFrame()

            # Normalize column names to our standard format
            data = data.rename(columns={
                'Open': 'open',
                'High': 'high',
                'Low': 'low',
                'Close': 'close',
                'Volume': 'volume'
            })

            # Select only OHLCV columns
            data = data[['open', 'high', 'low', 'close', 'volume']].copy()

            # Remove rows with invalid data
            data = data.dropna()
            data = data[data['volume'] > 0]  # Remove zero volume candles
            data = data[(data[['open', 'high', 'low', 'close']] > 0).all(axis=1)]  # Remove zero prices

            # Add symbol and timeframe columns
            data['symbol'] = symbol
            data['timeframe'] = interval

            # Reset index to have timestamp as a column
            data.reset_index(inplace=True)
            data.rename(columns={'Datetime': 'timestamp'}, inplace=True)

            return data

        except Exception as e:
            print(f"❌ Error fetching data for {symbol}: {e}")
            return pd.DataFrame()

    def is_market_open(self) -> bool:
        """
        Check if NSE market is currently open.

        NSE trading hours: 9:15 AM to 3:30 PM IST (Monday to Friday)
        """
        import pytz

        try:
            # Get current time in IST
            ist = pytz.timezone('Asia/Kolkata')
            now_ist = datetime.now(ist)

            # Check if it's a weekday (Monday = 0, Sunday = 6)
            if now_ist.weekday() > 4:  # Saturday or Sunday
                return False

            # Check trading hours (9:15 AM to 3:30 PM IST)
            market_open = now_ist.replace(hour=9, minute=15, second=0, microsecond=0)
            market_close = now_ist.replace(hour=15, minute=30, second=0, microsecond=0)

            return market_open <= now_ist <= market_close

        except Exception:
            # If timezone info is not available, assume market is closed
            return False

    def get_current_price(self, symbol: str) -> Optional[float]:
        """
        Get current price for a symbol.

        Args:
            symbol: Yahoo symbol format

        Returns:
            Optional[float]: Current price or None if unavailable
        """
        try:
            ticker = yf.Ticker(symbol)
            info = ticker.info

            # Try different price fields in order of preference
            price_fields = ['currentPrice', 'regularMarketPrice', 'previousClose']

            for field in price_fields:
                if field in info and info[field]:
                    return float(info[field])

            return None

        except Exception as e:
            print(f"❌ Error getting current price for {symbol}: {e}")
            return None

    def get_current_quote(self, symbol: str) -> Optional[dict]:
        """
        Get current market quote for a symbol.

        Args:
            symbol: Yahoo symbol format

        Returns:
            Optional[dict]: Quote data or None
        """
        try:
            ticker = yf.Ticker(symbol)
            info = ticker.info
            
            price = None
            price_fields = ['currentPrice', 'regularMarketPrice', 'previousClose']
            for field in price_fields:
                if field in info and info[field]:
                    price = float(info[field])
                    break
            
            if price is None:
                return None
                
            return {
                'price': price,
                'volume': info.get('volume', 0),
                'timestamp': datetime.now() # Yahoo info doesn't give precise tick time
            }

        except Exception as e:
            print(f"❌ Error getting current quote for {symbol}: {e}")
            return None

    def validate_symbol(self, symbol: str) -> bool:
        """
        Validate if symbol exists and is tradeable.

        Args:
            symbol: Yahoo symbol format

        Returns:
            bool: True if symbol is valid
        """
        try:
            ticker = yf.Ticker(symbol)
            info = ticker.info

            # Check if we got valid info
            return 'symbol' in info or 'shortName' in info

        except Exception:
            return False

    def get_nse_symbol(self, symbol: str) -> str:
        """
        Convert symbol to NSE Yahoo Finance format.

        Args:
            symbol: Base symbol (e.g., 'RELIANCE')

        Returns:
            str: Yahoo Finance NSE symbol (e.g., 'RELIANCE.NS')
        """
        if not symbol.endswith('.NS'):
            return f"{symbol}.NS"
        return symbol

    def get_popular_nse_stocks(self) -> List[str]:
        """
        Get list of popular NSE stocks for testing.

        Returns:
            List[str]: Yahoo Finance symbols for popular NSE stocks
        """
        return [
            'RELIANCE.NS',   # Reliance Industries
            'TCS.NS',        # Tata Consultancy Services
            'HDFCBANK.NS',   # HDFC Bank
            'INFY.NS',       # Infosys
            'HINDUNILVR.NS', # Hindustan Unilever
            'ICICIBANK.NS',  # ICICI Bank
            'KOTAKBANK.NS',  # Kotak Mahindra Bank
            'BHARTIARTL.NS', # Bharti Airtel
            'ITC.NS',        # ITC Limited
            'SBIN.NS',       # State Bank of India
            'ASIANPAINT.NS', # Asian Paints
            'MARUTI.NS',     # Maruti Suzuki
            'LT.NS',         # Larsen & Toubro
            'AXISBANK.NS',   # Axis Bank
            'WIPRO.NS',      # Wipro
        ]


class AlphaVantageProvider(DataProvider):
    """
    Alpha Vantage data provider (requires API key).

    More reliable for production use but requires paid API key.
    """

    def __init__(self, api_key: Optional[str] = None):
        """
        Initialize Alpha Vantage provider.

        Args:
            api_key: Alpha Vantage API key (or set ALPHA_VANTAGE_API_KEY env var)
        """
        self.api_key = api_key or os.getenv('ALPHA_VANTAGE_API_KEY')
        self.provider_name = "Alpha Vantage"

        if not self.api_key:
            raise ValueError("Alpha Vantage API key is required")

    def get_historical_data(
        self,
        symbol: str,
        start_date: datetime,
        end_date: datetime,
        interval: str = "5m",
    ) -> pd.DataFrame:
        """Alpha Vantage implementation (placeholder for now)."""
        # TODO: Implement Alpha Vantage API calls
        print("⚠️  Alpha Vantage provider not yet implemented")
        return pd.DataFrame()

    def is_market_open(self) -> bool:
        """Check if market is open (placeholder)."""
        return False

    def get_current_price(self, symbol: str) -> Optional[float]:
        """Get current price (placeholder)."""
        return None

    def get_current_quote(self, symbol: str) -> Optional[dict]:
        """Get current quote (placeholder)."""
        return None

    def validate_symbol(self, symbol: str) -> bool:
        """Validate symbol (placeholder)."""
        return False