#!/usr/bin/env python3
"""
Test script to verify environment variable loading.
"""

import os
import sys
from dotenv import load_dotenv

print("🔧 Testing environment variable loading...")
print("=" * 50)

print(f"1. Before loading .env:")
print(f"   DATA_PROVIDER = '{os.getenv('DATA_PROVIDER', 'NOT_SET')}'")
print(f"   UPSTOX_ACCESS_TOKEN = {'SET' if os.getenv('UPSTOX_ACCESS_TOKEN') else 'NOT_SET'}")

# Load .env file
print(f"\n2. Loading .env file...")
loaded = load_dotenv()
print(f"   .env file loaded: {loaded}")

print(f"\n3. After loading .env:")
print(f"   DATA_PROVIDER = '{os.getenv('DATA_PROVIDER', 'NOT_SET')}'")
print(f"   UPSTOX_ACCESS_TOKEN = {'SET' if os.getenv('UPSTOX_ACCESS_TOKEN') else 'NOT_SET'}")

# Test the data provider factory
print(f"\n4. Testing DataProviderFactory...")
try:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from core.market_data.data_factory import DataProviderFactory

    provider = DataProviderFactory.get_data_provider()
    print(f"   Provider created: {type(provider).__name__}")
    print(f"   Provider name: {provider.provider_name}")

except Exception as e:
    print(f"   ❌ Error: {e}")

print("\n" + "=" * 50)
print("✅ Environment test completed!")