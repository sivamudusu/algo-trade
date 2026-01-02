#!/usr/bin/env python3
"""
Analysis of 2025 WIPRO market data to find optimal strategy parameters.
"""

import sys
import os
import pandas as pd
import numpy as np
from datetime import datetime
from decimal import Decimal
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from core.market_data.market_data_service import MarketDataService
from core.database import init_database
from core.indicators.vwap import VWAPCalculator
from core.indicators.volume_sma import VolumeSMACalculator
from core.indicators.rsi import RSICalculator

def analyze_wipro_data():
    """Analyze 2025 WIPRO data."""
    print("📊 WIPRO 2025 Market Data Analysis")
    print("=" * 80)

    # Initialize database
    init_database()

    # Get full year of data
    service = MarketDataService()
    symbol = "WIPRO"
    start_date = datetime(2025, 1, 1)
    end_date = datetime(2025, 12, 31)

    print(f"📈 Loading {symbol} data from {start_date.date()} to {end_date.date()}")

    df = service.get_historical_data(
        symbol=symbol,
        start_date=start_date,
        end_date=end_date,
        interval="5m",
        from_database=True
    )

    if df.empty:
        print("❌ No data found!")
        return

    print(f"✅ Loaded {len(df):,} data points")

    # Calculate indicators
    vwap_calc = VWAPCalculator()
    vol_sma_calc = VolumeSMACalculator(period=20)
    rsi_calc = RSICalculator(period=14)
    
    vwaps = []
    vol_smas = []
    rsis = []
    
    for i, row in df.iterrows():
        v = vwap_calc.add_data_point(
            row['timestamp'], 
            Decimal(str(row['high'])), 
            Decimal(str(row['low'])), 
            Decimal(str(row['close'])), 
            int(row['volume'])
        )
        vwaps.append(float(v) if v else None)
        
        vs = vol_sma_calc.add_volume(row['timestamp'], int(row['volume']))
        vol_smas.append(vs)
        
        r = rsi_calc.update(float(row['close']))
        rsis.append(r)
        
    df['vwap'] = vwaps
    df['vol_sma'] = vol_smas
    df['rsi'] = rsis
    df['deviation_pct'] = (df['close'] - df['vwap']) / df['vwap'] * 100
    df['vol_multiplier'] = df['volume'] / df['vol_sma']
    
    df = df.dropna()
    
    print("\n🔍 DEVIATION STATS")
    print(df['deviation_pct'].describe(percentiles=[0.01, 0.05, 0.1, 0.25, 0.5, 0.75, 0.9, 0.95, 0.99]))
    
    print("\n🔍 VOLUME MULTIPLIER STATS")
    print(df['vol_multiplier'].describe())

    print("\n🔍 RSI STATS")
    print(df['rsi'].describe(percentiles=[0.05, 0.1, 0.2, 0.3, 0.7, 0.8, 0.9, 0.95]))

    # Find optimal entry thresholds
    print("\n🎯 TESTING SCENARIOS")
    for d_thresh in [-0.3, -0.4, -0.5]:
        for v_thresh in [1.1, 1.2, 1.3]:
            for r_thresh in [30, 35, 40]:
                signals = df[(df['deviation_pct'] <= d_thresh) & (df['vol_multiplier'] >= v_thresh) & (df['rsi'] <= r_thresh)]
                sig_count = len(signals)
            daily_avg = sig_count / df['timestamp'].dt.date.nunique()
            
            if 0.5 <= daily_avg <= 3.0:
                print(f"Dev <= {d_thresh}%, Vol >= {v_thresh}x: {sig_count} signals ({daily_avg:.2f}/day) -> GOOD")
            elif daily_avg > 0:
                print(f"Dev <= {d_thresh}%, Vol >= {v_thresh}x: {sig_count} signals ({daily_avg:.2f}/day)")

if __name__ == "__main__":
    analyze_wipro_data()
