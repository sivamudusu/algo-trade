#!/usr/bin/env python3
"""
Fetch full year historical data for a symbol and store it in the database.
"""

import os
import sys
from datetime import datetime, timedelta
from calendar import monthrange
import time
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Add project root to path
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from core.market_data.market_data_service import MarketDataService
from core.database import db_manager

def fetch_year_data(symbol, year, interval="5m"):
    """Fetch data for a symbol for an entire year, month by month."""
    print(f"🚀 Starting annual data fetch for {symbol} - Year: {year}")
    
    # Initialize database
    db_manager.initialize()
    db_manager.create_tables()
    
    service = MarketDataService()
    
    total_rows = 0
    
    for month in range(1, 13):
        # Calculate start and end of month
        start_date = datetime(year, month, 1)
        _, last_day = monthrange(year, month)
        end_date = datetime(year, month, last_day, 23, 59, 59)
        
        # Avoid fetching future data
        if start_date > datetime.now():
            print(f"Skipping {start_date.strftime('%B %Y')} - Future date.")
            continue
            
        if end_date > datetime.now():
            end_date = datetime.now()

        print(f"📅 Fetching {month:02d}/{year} data...")
        
        try:
            result = service.fetch_and_store_historical_data(
                symbol=symbol,
                start_date=start_date,
                end_date=end_date,
                interval=interval,
                validate=True
            )
            
            if result['success']:
                print(f"  ✅ Stored {result['rows_stored']} rows")
                total_rows += result['rows_stored']
            else:
                print(f"  ❌ Failed: {', '.join(result['errors'])}")
                
            # Rate limiting / Sleep to avoid hitting API limits
            time.sleep(2)
            
        except Exception as e:
            print(f"  ❌ Exception during month {month}: {e}")
            
    print(f"\n✨ Completed! Total rows stored for {symbol}: {total_rows}")
    return total_rows

if __name__ == "__main__":
    # Ensure UPSTOX_ACCESS_TOKEN is available if needed
    if os.getenv('DATA_PROVIDER') == 'UPSTOX' and not os.getenv('UPSTOX_ACCESS_TOKEN'):
        print("❌ UPSTOX_ACCESS_TOKEN not found. Deployment might fail.")
        
    symbol = "WIPRO"
    year = 2025
    
    fetch_year_data(symbol, year)
