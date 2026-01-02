"""
Data Provider Factory.

Responsible for creating the appropriate DataProvider instance based on configuration.
"""

import os
from typing import Optional

from .data_provider import DataProvider, YahooDataProvider
from .upstox_provider import UpstoxDataProvider

class DataProviderFactory:
    """Factory for creating data providers."""

    @staticmethod
    def get_data_provider() -> DataProvider:
        """
        Get data provider instance based on environment configuration.
        
        Env Vars:
        - DATA_PROVIDER: 'UPSTOX' or 'YAHOO' (default)
        """
        provider_type = os.getenv('DATA_PROVIDER', 'YAHOO').upper()

        print(f"🔧 DataProviderFactory: DATA_PROVIDER = '{provider_type}'")
        print(f"🔧 DataProviderFactory: UPSTOX_ACCESS_TOKEN = {'SET' if os.getenv('UPSTOX_ACCESS_TOKEN') else 'NOT_SET'}")

        if provider_type == 'UPSTOX':
            # Check if token is available
            if not os.getenv('UPSTOX_ACCESS_TOKEN'):
                print("⚠️  DATA_PROVIDER is UPSTOX but UPSTOX_ACCESS_TOKEN not set. Falling back to Yahoo.")
                return YahooDataProvider()

            try:
                print("✨ Initializing Upstox Data Provider...")
                return UpstoxDataProvider()
            except Exception as e:
                print(f"❌ Failed to initialize Upstox Provider: {e}. Falling back to Yahoo.")
                return YahooDataProvider()

        # Default to Yahoo
        print(f"📊 Using Yahoo Data Provider (default for provider_type='{provider_type}')")
        return YahooDataProvider()
