"""
Market data service for fetching and managing OHLCV data.

This module provides:
- Historical data fetching from various sources
- Real-time data streaming (planned)
- Data normalization and validation
- Storage management for backtesting
"""

from .data_provider import DataProvider, YahooDataProvider
from .upstox_provider import UpstoxDataProvider
from .market_data_service import MarketDataService
from .data_validator import DataValidator

__all__ = [
    "DataProvider",
    "YahooDataProvider",
    "UpstoxDataProvider",
    "MarketDataService",
    "DataValidator",
]