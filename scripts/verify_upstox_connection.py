"""
Script to verify Upstox API connection.

Usage:
    python scripts/verify_upstox_connection.py
"""

import os
import sys
from datetime import datetime, timedelta
import pandas as pd
# import upstox_client # Not needed for basic verification

# Add project root to path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    print("❌ python-dotenv not installed. Run: pip install python-dotenv")

from core.market_data.upstox_provider import UpstoxDataProvider

def main():
    print("🧪 Verifying Upstox Connection...")
    print("="*40)
    
    # Check env vars
    token = os.getenv("UPSTOX_ACCESS_TOKEN")
    sandbox = os.getenv("UPSTOX_SANDBOX_MODE")
    
    print(f"Token Present: {'✅ Yes' if token else '❌ No'}")
    print(f"Sandbox Mode:  {sandbox}")
    
    if not token:
        print("❌ Please set UPSTOX_ACCESS_TOKEN in .env")
        return

    try:
        provider = UpstoxDataProvider()
        
        # Test Symbol
        symbol = "RELIANCE"
        print(f"\n📊 Fetching data for {symbol}...")
        
        # 1. Test Historical Data
        end_date = datetime.now()
        start_date = end_date - timedelta(days=5)
        
        print("\n1. Testing Historical Data (5 days 30m)...")
        df = provider.get_historical_data(symbol, start_date, end_date, interval="30m")
        
        if not df.empty:
            print(f"   ✅ Success! Received {len(df)} candles.")
            print(df.head(3))
            print("...")
            print(df.tail(3))
        else:
            print("   ❌ Failed to fetch historical data (or no data returned).")

        # 2. Test Current Price
        print(f"\n2. Testing Current Price for {symbol}...")
        price = provider.get_current_price(symbol)
        
        if price:
            print(f"   ✅ Success! Current Price: {price}")
        else:
            print("   ❌ Failed to fetch current price.")

    except Exception as e:
        print(f"\n❌ Exception during verification: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    main()
