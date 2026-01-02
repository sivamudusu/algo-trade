#!/usr/bin/env python3
"""
Debug script to analyze why no signals are being generated.
"""

import sys
import os
from datetime import datetime, timedelta
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core.strategy.vwap_mean_reversion import VWAPMeanReversionStrategy
from core.market_data.market_data_service import MarketDataService
from core.models.market_data import MarketData
from core.database import init_database

def analyze_signal_conditions():
    """Analyze why no signals are being generated for RELIANCE."""
    print("🔍 Analyzing Signal Generation for RELIANCE")
    print("=" * 60)

    # Initialize database
    print("🔧 Initializing database...")
    init_database()

    # Initialize strategy
    strategy = VWAPMeanReversionStrategy(volume_sma_period=20)

    # Get recent market data FIRST
    service = MarketDataService()
    end_date = datetime.now()
    start_date = end_date - timedelta(days=30)  # Last month

    print(f"📊 Fetching RELIANCE data from {start_date.date()} to {end_date.date()}")

    df = service.get_historical_data(
        symbol="RELIANCE",
        start_date=start_date,
        end_date=end_date,
        interval="5m",
        from_database=True
    )

    if df.empty:
        print("❌ No data found in database. Run data fetching first.")
        return

    print(f"✅ Found {len(df)} data points")

    # STEP 1: Warm up indicators with first 25 data points
    print("🔥 Warming up indicators...")
    warmup_points = min(25, len(df))
    for i, (_, row) in enumerate(df.head(warmup_points).iterrows()):
        market_data = MarketData(
            symbol=row['symbol'],
            timestamp=row['timestamp'],
            timeframe=row['timeframe'],
            open=row['open'],
            high=row['high'],
            low=row['low'],
            close=row['close'],
            volume=row['volume']
        )
        strategy.process_market_data(market_data)
        if (i + 1) % 5 == 0:
            print(f"  Processed {i + 1}/{warmup_points} warmup points...")

    # STEP 2: Try to activate strategy after warmup
    print("🚀 Attempting to activate strategy after warmup...")
    activation_result = strategy.activate_strategy()
    print(f"Strategy activation: {activation_result}")

    if not activation_result['success']:
        print("⚠️  Strategy activation still failed. Continuing analysis anyway...")

    # Process remaining data points for signal analysis
    signal_count = 0
    vwap_failures = 0
    volume_failures = 0
    both_failures = 0

    print("\n🧪 Processing remaining data and analyzing signal conditions...")
    print("Data Point | Signal | Reasoning")
    print("-" * 60)

    # Continue from after warmup points
    # process all remiaining data points
    remaining_df = df.iloc[warmup_points:warmup_points+1500]

    for i, (_, row) in enumerate(remaining_df.iterrows()):
        actual_index = warmup_points + i  # Adjust index for display

        # Create MarketData object
        market_data = MarketData(
            symbol=row['symbol'],
            timestamp=row['timestamp'],
            timeframe=row['timeframe'],
            open=row['open'],
            high=row['high'],
            low=row['low'],
            close=row['close'],
            volume=row['volume']
        )

        # Process through strategy
        result = strategy.process_market_data(market_data)
        signal = result.get('signal', {})
        signal_type = signal.get('signal_type')

        # Analyze signal reasoning
        reasoning = signal.get('reasoning', [])

        # Print every 10th data point with detailed reasoning
        if i % 10 == 0:
            signal_str = "YES" if signal_type and signal_type.value != "NO_SIGNAL" else "NO"
            reason_str = "; ".join(reasoning) if reasoning else "No reason provided"
            print(f"{actual_index:>9} | Signal: {signal_str:<3} | {reason_str}")

        # Get signal conditions for analysis
        if 'current_conditions' in signal:
            conditions = signal['current_conditions']

            if conditions.get('ready', False):
                vwap_dev = conditions.get('price_deviation_pct', 0)
                vol_multi = conditions.get('volume_multiplier', 0)
                vwap_ok = conditions.get('vwap_condition', False)
                vol_ok = conditions.get('volume_condition', False)

                # Count failures
                if not vwap_ok:
                    vwap_failures += 1
                if not vol_ok:
                    volume_failures += 1
                if not vwap_ok and not vol_ok:
                    both_failures += 1

                if signal_type and signal_type.value != "NO_SIGNAL":
                    signal_count += 1
                    print(f"🎯 SIGNAL #{signal_count} at point {actual_index}: {signal_type.value}")

        else:
            # Indicators not ready yet
            if "not ready" in reason_str.lower() or "indicators" in reason_str.lower():
                if i % 20 == 0:  # Print less frequently for warmup
                    print(f"         | Warmup: {reason_str}")

    # Print analysis summary
    print("\n" + "=" * 60)
    print("📋 ANALYSIS SUMMARY")
    print("=" * 60)

    strategy_config = strategy.get_strategy_status()['configuration']
    print(f"Current Strategy Parameters:")
    print(f"  - VWAP Threshold: {strategy_config['vwap_threshold']}%")
    print(f"  - Volume Threshold: {strategy_config['volume_threshold']}x")

    print(f"\nResults from {min(len(df), 100)} data points:")
    print(f"  - Signals Generated: {signal_count}")
    print(f"  - VWAP condition failures: {vwap_failures}")
    print(f"  - Volume condition failures: {volume_failures}")
    print(f"  - Both conditions failed: {both_failures}")

    if signal_count == 0:
        print(f"\n🔧 RECOMMENDATIONS to generate more signals:")
        print(f"  1. Reduce VWAP threshold from {strategy_config['vwap_threshold']}% to 0.5%")
        print(f"  2. Reduce Volume threshold from {strategy_config['volume_threshold']}x to 1.2x")
        print(f"  3. Check if market data has sufficient volatility")

        if vwap_failures > volume_failures:
            print(f"  4. Main issue: VWAP deviations are too small (<{strategy_config['vwap_threshold']}%)")
        elif volume_failures > vwap_failures:
            print(f"  5. Main issue: Volume spikes are too small (<{strategy_config['volume_threshold']}x)")
        else:
            print(f"  6. Both conditions are equally problematic")

if __name__ == "__main__":
    try:
        analyze_signal_conditions()
    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()