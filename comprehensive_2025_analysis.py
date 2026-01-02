#!/usr/bin/env python3
"""
Comprehensive 2025 data analysis using the working strategy approach.
"""

import sys
import os
import numpy as np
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

def analyze_full_year_data():
    """Comprehensive analysis of 2025 data using strategy approach."""
    print("📊 Comprehensive 2025 Data Analysis")
    print("=" * 80)

    # Initialize database
    print("🔧 Initializing database...")
    init_database()

    # Get full year of data
    service = MarketDataService()
    start_date = datetime(2025, 1, 1)
    end_date = datetime(2025, 12, 31)

    print(f"📈 Analyzing RELIANCE data from {start_date.date()} to {end_date.date()}")

    df = service.get_historical_data(
        symbol="RELIANCE.NS",
        start_date=start_date,
        end_date=end_date,
        interval="5m",
        from_database=True
    )

    if df.empty:
        print("❌ No data found! Please fetch data first.")
        return

    print(f"✅ Loaded {len(df):,} data points")

    # Print basic statistics
    print_data_statistics(df)

    # Test different strategy parameter combinations
    parameter_scenarios = [
        {"vwap_thresh": 1.0, "vol_thresh": 1.5, "name": "Current Strategy (Conservative)"},
        {"vwap_thresh": 0.7, "vol_thresh": 1.3, "name": "Moderate Strategy"},
        {"vwap_thresh": 0.5, "vol_thresh": 1.2, "name": "Balanced Strategy"},
        {"vwap_thresh": 0.3, "vol_thresh": 1.1, "name": "Aggressive Strategy"},
        {"vwap_thresh": 0.4, "vol_thresh": 1.0, "name": "Very Aggressive Strategy"},
    ]

    results = {}

    for scenario in parameter_scenarios:
        print(f"\n{'='*80}")
        print(f"🧪 TESTING: {scenario['name']}")
        print(f"Parameters: VWAP ≤ -{scenario['vwap_thresh']}%, Volume ≥ {scenario['vol_thresh']}x")
        print('='*80)

        # Test this scenario
        scenario_results = test_strategy_scenario(df, scenario['vwap_thresh'], scenario['vol_thresh'])
        results[scenario['name']] = scenario_results

    # Analyze and recommend best strategy
    best_strategy = analyze_results_and_recommend(results)

    return results, best_strategy


def print_data_statistics(df):
    """Print comprehensive data statistics."""
    print("\n📋 DATA OVERVIEW")
    print("=" * 50)

    print(f"Date Range: {df['timestamp'].min().date()} to {df['timestamp'].max().date()}")
    print(f"Total Data Points: {len(df):,}")
    print(f"Trading Days: {df['timestamp'].dt.date.nunique():,}")

    # Price statistics
    print(f"\nPrice Statistics:")
    print(f"  Highest: ₹{df['high'].max():.2f}")
    print(f"  Lowest: ₹{df['low'].min():.2f}")
    print(f"  Average: ₹{df['close'].mean():.2f}")

    # Volume statistics
    print(f"\nVolume Statistics:")
    print(f"  Average: {df['volume'].mean():,.0f}")
    print(f"  Max: {df['volume'].max():,.0f}")
    print(f"  Min: {df['volume'].min():,.0f}")

    # Calculate daily stats
    daily_data = df.groupby(df['timestamp'].dt.date).agg({
        'open': 'first',
        'high': 'max',
        'low': 'min',
        'close': 'last',
        'volume': 'sum'
    }).reset_index()

    daily_data['daily_return'] = (daily_data['close'] - daily_data['open']) / daily_data['open'] * 100
    daily_data['daily_range'] = (daily_data['high'] - daily_data['low']) / daily_data['open'] * 100

    print(f"\nDaily Movement Statistics:")
    print(f"  Average Daily Return: {daily_data['daily_return'].mean():.2f}%")
    print(f"  Average Daily Range: {daily_data['daily_range'].mean():.2f}%")
    print(f"  Max Daily Gain: {daily_data['daily_return'].max():.2f}%")
    print(f"  Max Daily Loss: {daily_data['daily_return'].min():.2f}%")
    print(f"  Volatility (std): {daily_data['daily_return'].std():.2f}%")


def test_strategy_scenario(df, vwap_threshold, volume_threshold):
    """Test a specific strategy parameter scenario."""

    # Initialize strategy with custom parameters by temporarily setting env vars
    os.environ['VWAP_DEVIATION_THRESHOLD'] = str(vwap_threshold)
    os.environ['VOLUME_MULTIPLIER_THRESHOLD'] = str(volume_threshold)

    strategy = VWAPMeanReversionStrategy(volume_sma_period=20)

    # STEP 1: Warm up with first 25 data points
    print("🔥 Warming up indicators...")
    warmup_count = min(25, len(df))

    for i, (_, row) in enumerate(df.head(warmup_count).iterrows()):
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

    # STEP 2: Activate strategy
    print("🚀 Activating strategy...")
    activation_result = strategy.activate_strategy()
    print(f"Activation: {activation_result}")

    if not activation_result['success']:
        print("⚠️  Strategy activation failed!")
        return {
            'success': False,
            'error': activation_result['message']
        }

    # STEP 3: Process remaining data and collect signals
    print("📊 Processing data and collecting signals...")

    signals = []
    signal_count = 0
    vwap_failures = 0
    volume_failures = 0
    both_failures = 0
    trading_hour_failures = 0

    # Process data after warmup
    remaining_df = df.iloc[warmup_count:]

    for i, (_, row) in enumerate(remaining_df.iterrows()):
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

        # Count signals
        if signal_type and hasattr(signal_type, 'value') and signal_type.value != "NO_SIGNAL":
            signal_count += 1
            signals.append({
                'timestamp': row['timestamp'],
                'signal_type': signal_type.value,
                'price': row['close'],
                'reasoning': signal.get('reasoning', [])
            })

        # Analyze failure reasons
        if 'current_conditions' in signal:
            conditions = signal['current_conditions']
            if conditions.get('ready', False):
                vwap_condition = conditions.get('vwap_condition', False)
                volume_condition = conditions.get('volume_condition', False)

                if not vwap_condition:
                    vwap_failures += 1
                if not volume_condition:
                    volume_failures += 1
                if not vwap_condition and not volume_condition:
                    both_failures += 1

        # Check trading hours failures
        reasoning = signal.get('reasoning', [])
        if any('trading hours' in reason.lower() for reason in reasoning):
            trading_hour_failures += 1

        # Print progress
        if (i + 1) % 5000 == 0:
            print(f"  Processed {i + 1:,}/{len(remaining_df):,} points... Signals: {signal_count}")

    # Calculate statistics
    total_points = len(remaining_df)
    trading_days = remaining_df['timestamp'].dt.date.nunique()

    results = {
        'success': True,
        'parameters': {
            'vwap_threshold': vwap_threshold,
            'volume_threshold': volume_threshold
        },
        'data_stats': {
            'total_points': total_points,
            'trading_days': trading_days,
            'warmup_points': warmup_count
        },
        'signal_stats': {
            'total_signals': signal_count,
            'signals_per_day': signal_count / trading_days if trading_days > 0 else 0,
            'signal_frequency': signal_count / total_points * 100 if total_points > 0 else 0
        },
        'failure_analysis': {
            'vwap_failures': vwap_failures,
            'volume_failures': volume_failures,
            'both_failures': both_failures,
            'trading_hour_failures': trading_hour_failures
        },
        'signals': signals[:10] if signals else []  # Keep first 10 signals as examples
    }

    # Print results
    print(f"\n📊 RESULTS:")
    print(f"  Total Signals: {signal_count:,}")
    print(f"  Signals per Day: {results['signal_stats']['signals_per_day']:.2f}")
    print(f"  Signal Frequency: {results['signal_stats']['signal_frequency']:.3f}%")

    print(f"\n⚠️  FAILURE ANALYSIS:")
    print(f"  VWAP condition failures: {vwap_failures:,}")
    print(f"  Volume condition failures: {volume_failures:,}")
    print(f"  Both conditions failed: {both_failures:,}")
    print(f"  Trading hours failures: {trading_hour_failures:,}")

    if signals:
        print(f"\n🎯 SAMPLE SIGNALS:")
        for i, sig in enumerate(signals[:5]):
            print(f"  {i+1}. {sig['timestamp']} - {sig['signal_type']} at ₹{sig['price']:.2f}")

    return results


def analyze_results_and_recommend(results):
    """Analyze all scenario results and recommend the best strategy."""
    print(f"\n{'='*80}")
    print("🏆 STRATEGY RECOMMENDATION ANALYSIS")
    print('='*80)

    print(f"\n📊 SCENARIO COMPARISON:")
    print(f"{'Strategy Name':<35} {'Signals':<8} {'Per Day':<8} {'Frequency':<10}")
    print("-" * 70)

    best_scenario = None
    best_score = 0

    for name, data in results.items():
        if not data.get('success', False):
            print(f"{name:<35} {'FAILED':<8}")
            continue

        signals = data['signal_stats']['total_signals']
        per_day = data['signal_stats']['signals_per_day']
        frequency = data['signal_stats']['signal_frequency']

        print(f"{name:<35} {signals:<8,} {per_day:<8.2f} {frequency:<10.3f}%")

        # Score based on practical signal frequency (1-5 signals per day ideal)
        if 1 <= per_day <= 5:
            score = 10  # Ideal
        elif 0.5 <= per_day < 1:
            score = 8   # Acceptable but low
        elif 5 < per_day <= 8:
            score = 7   # Acceptable but high
        elif 0.2 <= per_day < 0.5:
            score = 6   # Too low
        else:
            score = 3   # Too extreme

        if score > best_score:
            best_score = score
            best_scenario = name

    print(f"\n🏆 RECOMMENDED STRATEGY: {best_scenario}")

    if best_scenario and best_scenario in results:
        best_params = results[best_scenario]['parameters']
        best_stats = results[best_scenario]['signal_stats']

        print(f"\n📋 RECOMMENDED PARAMETERS:")
        print(f"   VWAP_DEVIATION_THRESHOLD={best_params['vwap_threshold']}")
        print(f"   VOLUME_MULTIPLIER_THRESHOLD={best_params['volume_threshold']}")

        print(f"\n📊 EXPECTED PERFORMANCE:")
        print(f"   Daily Signals: {best_stats['signals_per_day']:.2f}")
        print(f"   Annual Signals: {best_stats['total_signals']:,}")
        print(f"   Signal Frequency: {best_stats['signal_frequency']:.3f}%")

        # Generate .env file update
        print(f"\n📝 UPDATE YOUR .env FILE:")
        print(f"# Optimized strategy parameters based on 2025 data analysis")
        print(f"VWAP_DEVIATION_THRESHOLD={best_params['vwap_threshold']}")
        print(f"VOLUME_MULTIPLIER_THRESHOLD={best_params['volume_threshold']}")

        # Next steps
        print(f"\n✅ NEXT STEPS:")
        print(f"   1. Update .env file with recommended parameters")
        print(f"   2. Restart APIs to pick up new parameters")
        print(f"   3. Run backtesting with new parameters")
        print(f"   4. Monitor and fine-tune based on results")

        return {
            'name': best_scenario,
            'parameters': best_params,
            'stats': best_stats,
            'data': results[best_scenario]
        }

    return None


if __name__ == "__main__":
    try:
        results, best_strategy = analyze_full_year_data()
        print(f"\n🎉 Analysis completed successfully!")

    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()