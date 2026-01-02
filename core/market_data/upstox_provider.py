"""
Upstox Data Provider implementation.

Uses the official upstox-python-sdk to fetch market data.
Requires UPSTOX_ACCESS_TOKEN env variable to be set (managed by auth script).
"""

import os
import time
from datetime import datetime, timedelta
from typing import Optional, List
import pandas as pd
import pytz

# Import Upstox SDK
import upstox_client
from upstox_client.rest import ApiException

from .data_provider import DataProvider
from ..config.config_manager import get_config


class UpstoxDataProvider(DataProvider):
    """
    Upstox API data provider.
    
    Requires:
    - UPSTOX_ACCESS_TOKEN in env vars (valid for 24 hours)
    """

    def __init__(self):
        """Initialize Upstox provider."""
        self.provider_name = "Upstox API"
        self.access_token = os.getenv('UPSTOX_ACCESS_TOKEN')
        
        if not self.access_token:
            print("⚠️  UPSTOX_ACCESS_TOKEN not found. Run scripts/upstox_auth.py to generate it.")
            # We don't raise error here to allow app to start, but API calls will fail
            
        # Configure API client
        self.configuration = upstox_client.Configuration()
        
        # Check for Sandbox Mode
        self.is_sandbox = os.getenv('UPSTOX_SANDBOX_MODE', 'false').lower() == 'true'
        if self.is_sandbox:
            print("🧪 Upstox Provider running in SANDBOX mode")
            # Note: Upstox Python SDK configuration.host might default to production.
            # We need to explicitly set it for sandbox if the SDK doesn't auto-detect or if we want to force it.
            # Official Sandbox URL: https://api-sandbox.upstox.com/v2
            self.configuration.host = "https://api-sandbox.upstox.com/v2"
            
        self.configuration.access_token = self.access_token
        self.api_client = upstox_client.ApiClient(self.configuration)
        
        # Initialize APIs
        self.history_api = upstox_client.HistoryApi(self.api_client)
        self.market_quote_api = upstox_client.MarketQuoteApi(self.api_client)
        
        # Cache for symbol info to avoid repeated lookups
        self.symbol_cache = {}

    def get_historical_data(
        self,
        symbol: str,
        start_date: datetime,
        end_date: datetime,
        interval: str = "5m",
    ) -> pd.DataFrame:
        """
        Fetch historical data from Upstox.
        
        Args:
            symbol: Trading symbol (e.g., 'RELIANCE.NS')
            start_date: Start datetime
            end_date: End datetime
            interval: Data interval ('1m', '5m', '30m', '1d', etc.)
            
        Returns:
            pd.DataFrame: OHLCV data
        """
        if not self.access_token:
            print("❌ Upstox access token missing")
            return pd.DataFrame()

        try:
            # Convert symbol to instrument key (e.g., NSE_EQ|INE002A01018)
            # For MVP, we assume format like 'RELIANCE.NS' -> 'NSE_EQ|INE...' mapping needed.
            # But Upstox uses ISIN or specific instrument keys.
            # Simplification: We will accept direct instrument keys or try to resolve.
            # Ideally, we need a SymbolMapper. For now, let's assume valid Instrument Key is passed 
            # OR we implement a simple lookup for common stocks.
            instrument_key = self._resolve_instrument_key(symbol)
            
            # Map interval to Upstox format
            # Upstox supports: 1minute, 30minute, day, week, month
            upstox_interval = self._map_interval(interval)
            
            # Upstox API expects dates in YYYY-MM-DD
            from_date = start_date.strftime("%Y-%m-%d")
            to_date = end_date.strftime("%Y-%m-%d")
            
            print(f"📊 Fetching Upstox data for {instrument_key} ({upstox_interval})")
            
            # API Call
            api_response = self.history_api.get_historical_candle_data1(
                instrument_key=instrument_key,
                interval=upstox_interval,
                to_date=to_date,
                from_date=from_date,
                api_version="2.0"
            )
            
            if api_response.status != "success" or not api_response.data:
                print(f"❌ No data returned from Upstox for {symbol}")
                return pd.DataFrame()
                
            # Parse candles: [timestamp, open, high, low, close, volume, oi]
            candles = api_response.data.candles
            if not candles:
                return pd.DataFrame()
                
            # Convert to list of dicts for DataFrame
            data = []
            for candle in candles:
                # Upstox timestamp format: "2023-11-20T09:15:00+05:30"
                data.append({
                    'timestamp': pd.to_datetime(candle[0]),
                    'open': float(candle[1]),
                    'high': float(candle[2]),
                    'low': float(candle[3]),
                    'close': float(candle[4]),
                    'volume': int(candle[5]),
                    'symbol': symbol,
                    'timeframe': interval
                })
                
            df = pd.DataFrame(data)
            
            # Sort by timestamp
            df = df.sort_values('timestamp')

            # Resample to the requested interval if possible
            if interval == "5m" and upstox_interval == "1minute":
                df.set_index('timestamp', inplace=True)
                resampled = df.resample('5min').agg({
                    'open': 'first',
                    'high': 'max',
                    'low': 'min',
                    'close': 'last',
                    'volume': 'sum',
                    'symbol': 'first',
                    'timeframe': 'first'
                }).dropna()
                resampled.reset_index(inplace=True)
                # Ensure timeframe is set correctly after aggregation
                resampled['timeframe'] = '5m'
                return resampled
            
            return df
            
        except ApiException as e:
            print(f"❌ Upstox API Exception: {e}")
            return pd.DataFrame()
        except Exception as e:
            print(f"❌ Error fetching Upstox data: {e}")
            return pd.DataFrame()

    def get_current_price(self, symbol: str) -> Optional[float]:
        """Get current LTP from Upstox."""
        quote = self.get_current_quote(symbol)
        if quote:
            return quote['price']
        return None

    def get_current_quote(self, symbol: str) -> Optional[dict]:
        """
        Get current market quote (price, volume, timestamp) from Upstox.
        
        Returns:
            dict: {'price': float, 'volume': int, 'timestamp': datetime}
        """
        if not self.access_token:
            return None
            
        try:
            instrument_key = self._resolve_instrument_key(symbol)
            
            # Get full market quote
            api_response = self.market_quote_api.get_full_market_quote(
                symbol=instrument_key,
                api_version="2.0"
            )
            
            if api_response.status == "success" and api_response.data:
                # Upstox returns key like 'NSE_EQ:RELIANCE'
                quote = next(iter(api_response.data.values()))
                
                if quote and quote.last_price:
                    # Parse timestamp from last_trade_time if available, else now
                    # timestamp format from upstox quote is usually milliseconds epoch string or similar?
                    # quote.last_trade_time is usually "163..." (string epoch)
                    ts = datetime.now()
                    if quote.last_trade_time:
                         try:
                             # Upstox V2 last_trade_time is string epoch in millis
                             ts = datetime.fromtimestamp(int(quote.last_trade_time) / 1000.0)
                         except:
                             pass
                    
                    return {
                        'price': float(quote.last_price),
                        'volume': int(quote.volume) if quote.volume else 0,
                        'timestamp': ts
                    }
                    
            return None
            
        except Exception as e:
            print(f"❌ Error fetching Quote: {e}")
            return None

    def is_market_open(self) -> bool:
        """Check if NSE market is open."""
        # Standard NSE timing check
        ist = pytz.timezone('Asia/Kolkata')
        now_ist = datetime.now(ist)

        if now_ist.weekday() > 4:  # Sat/Sun
            return False

        market_open = now_ist.replace(hour=9, minute=15, second=0, microsecond=0)
        market_close = now_ist.replace(hour=15, minute=30, second=0, microsecond=0)

        return market_open <= now_ist <= market_close

    def validate_symbol(self, symbol: str) -> bool:
        """Simple check if we can resolve the symbol."""
        try:
            return self._resolve_instrument_key(symbol) is not None
        except:
            return False

    def _map_interval(self, interval: str) -> str:
        """Map generic intervals to Upstox API constants."""
        mapping = {
            "1m": "1minute",
            "5m": "30minute", # Upstox V2 historical API has limited intervals: 1min, 30min, day, week, month
              # Wait, checking docs... Upstox V2 supports: 1minute, 30minute, day, week, month.
              # Attempting to request 5m usually requires resampling 1m data locally or using 1m.
              # For this implementation, I will map 5m to 1minute and let upstream handle it, 
              # OR just request 1minute and return.
              # Actually, if I request 1minute, I get 1minute candles. 
              # Strategy expects 5m.
              # Ideally we should resample. For now, let's map '5m' -> '1minute' and LOG A WARNING
              # that we are fetching granular data.
              # BETTER: Let's use 1minute and assume the strategy Engine resamples if needed.
              # Or, we return 1minute data and let it be.
            "30m": "30minute",
            "1d": "day",
            "1wk": "week",
            "1mo": "month"
        }
        
        # Default to 1minute for intraday if not 30m
        if interval.endswith('m') and interval != '30m':
             return "1minute"
             
        return mapping.get(interval, "1minute")

    def _resolve_instrument_key(self, symbol: str) -> str:
        """
        Resolve user symbol (e.g. 'RELIANCE') to Upstox Instrument Key.
        
        This is a simplistic mapper. In production, we should download the 
        complete instrument list from Upstox and lookup ISIN/Token.
        
        For MVP, we will try to format it as standard NSE/BSE key if it looks like one,
        or expect the user to pass the correct key (e.g. 'NSE_EQ|INE002A01018').
        """
        # If already looks like a key formatted manualy
        if "|" in symbol:
            return symbol
            
        # If it ends with .NS, assume NSE Equity
        clean_symbol = symbol
        if symbol.endswith('.NS'):
            clean_symbol = symbol.replace('.NS', '')
        
        # Problem: Upstox needs ISIN or Token. 
        # However, for some endpoints they accept 'NSE_EQ|RELIANCE'. 
        # NOTE: Upstox V2 mostly adheres to 'NSE_EQ|INE...' standard or 'NSE_EQ|TOKEN'.
        # BUT they also support 'NSE_EQ|RELIANCE' in some contexts or have a search API.
        
        # Since we can't search without token efficiently in this loop,
        # We will use temporary hardcoded mapping for the popular stocks for testing.
        
        mapping = {
            'NIFTY50': 'NSE_INDEX|Nifty 50',  # NIFTY50 Index
            'RELIANCE': 'NSE_EQ|INE002A01018',
            'TCS': 'NSE_EQ|INE467B01029',
            'HDFCBANK': 'NSE_EQ|INE040A01034',
            'INFY': 'NSE_EQ|INE009A01021',
            'SBIN': 'NSE_EQ|INE062A01020',
            'ICICIBANK': 'NSE_EQ|INE090A01021',
            'HINDUNILVR': 'NSE_EQ|INE030A01027',
            'BHARTIARTL': 'NSE_EQ|INE397D01024',
            'ITC': 'NSE_EQ|INE154A01025',
            'KOTAKBANK': 'NSE_EQ|INE237A01028',
            'ASIANPAINT': 'NSE_EQ|INE021A01026',
            'MARUTI': 'NSE_EQ|INE585B01010',
            'LT': 'NSE_EQ|INE018A01030',
            'AXISBANK': 'NSE_EQ|INE238A01034',
            'WIPRO': 'NSE_EQ|INE075A01022',
            # Add more as needed
        }
        if clean_symbol in mapping:
            return mapping[clean_symbol]
            
        # If not in map, try constructing standard format hoping it works or user provided proper key
        return f"NSE_EQ|{clean_symbol}"

    def get_popular_nse_stocks(self) -> List[str]:
        """
        Get list of popular NSE stocks and indices for testing with Upstox.

        Returns:
            List[str]: Symbols that can be resolved by Upstox provider
        """
        return [
            'NIFTY50',      # NIFTY50 Index
            'RELIANCE',     # Reliance Industries
            'TCS',          # Tata Consultancy Services
            'HDFCBANK',     # HDFC Bank
            'INFY',         # Infosys
            'SBIN',         # State Bank of India
            'ICICIBANK',    # ICICI Bank
            'HINDUNILVR',   # Hindustan Unilever
            'BHARTIARTL',   # Bharti Airtel
            'ITC',          # ITC Limited
            'KOTAKBANK',    # Kotak Mahindra Bank
            'ASIANPAINT',   # Asian Paints
            'MARUTI',       # Maruti Suzuki
            'LT',           # Larsen & Toubro
            'AXISBANK',     # Axis Bank
            'WIPRO',        # Wipro
        ]
