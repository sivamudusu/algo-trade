#!/usr/bin/env python3
"""
Comprehensive analysis of 2025 market data to understand patterns and design optimal strategy.
"""

import sys
import os
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from dotenv import load_dotenv
import matplotlib.pyplot as plt
import seaborn as sns

# Load environment variables
load_dotenv()

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core.market_data.market_data_service import MarketDataService
from core.database import init_database
from core.indicators.vwap import VWAPCalculator
from core.indicators.volume_sma import VolumeSMACalculator

def analyze_market_data():
    """Comprehensive analysis of 2025 market data."""
    print("📊 Comprehensive 2025 Market Data Analysis")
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

    # Basic data statistics
    print_basic_stats(df)

    # Calculate technical indicators
    df_with_indicators = calculate_indicators(df)

    # Analyze price movements and volatility
    analyze_price_patterns(df_with_indicators)

    # Analyze volume patterns
    analyze_volume_patterns(df_with_indicators)

    # Find actual trading opportunities
    opportunities = find_trading_opportunities(df_with_indicators)

    # Design optimal strategy parameters
    optimal_params = design_optimal_strategy(df_with_indicators, opportunities)

    # Generate strategy recommendations
    generate_strategy_recommendations(optimal_params, opportunities)

    return df_with_indicators, opportunities, optimal_params


def print_basic_stats(df):
    """Print basic statistics about the data."""
    print("\n📋 BASIC DATA STATISTICS")
    print("=" * 50)

    # Date range
    print(f"Date Range: {df['timestamp'].min().date()} to {df['timestamp'].max().date()}")
    print(f"Total Trading Days: {df['timestamp'].dt.date.nunique():,}")
    print(f"Total Data Points: {len(df):,}")

    # Price statistics
    print(f"\nPrice Statistics:")
    print(f"  Highest Price: ₹{df['high'].max():.2f}")
    print(f"  Lowest Price: ₹{df['low'].min():.2f}")
    print(f"  Average Price: ₹{df['close'].mean():.2f}")
    print(f"  Price Range: ₹{df['high'].max() - df['low'].min():.2f}")

    # Volume statistics
    print(f"\nVolume Statistics:")
    print(f"  Average Volume: {df['volume'].mean():,.0f}")
    print(f"  Max Volume: {df['volume'].max():,.0f}")
    print(f"  Min Volume: {df['volume'].min():,.0f}")

    # Calculate daily statistics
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


def calculate_indicators(df):
    """Calculate technical indicators for the data."""
    print("\n🔧 CALCULATING TECHNICAL INDICATORS")
    print("=" * 50)

    # Sort by timestamp
    df = df.sort_values('timestamp').copy()

    # Initialize calculators
    vwap_calc = VWAPCalculator()
    volume_sma_calc = VolumeSMACalculator(period=20)

    # Calculate indicators
    vwap_values = []
    volume_sma_values = []

    print("Processing data points...")
    for i, (_, row) in enumerate(df.iterrows()):
        # Update VWAP
        vwap_value = vwap_calc.add_data_point(
            timestamp=row['timestamp'],
            high=row['high'],
            low=row['low'],
            close=row['close'],
            volume=row['volume']
        )
        vwap_values.append(float(vwap_value) if vwap_value else None)

        # Update Volume SMA
        volume_sma_calc.add_volume(row['volume'], row['timestamp'])
        volume_sma_values.append(volume_sma_calc.get_current_value())

        if (i + 1) % 10000 == 0:
            print(f"  Processed {i + 1:,}/{len(df):,} points...")

    # Add indicators to dataframe
    df['vwap'] = vwap_values
    df['volume_sma'] = volume_sma_values

    # Calculate deviations
    df['price_vwap_deviation'] = ((df['close'] - df['vwap']) / df['vwap'] * 100)
    df['volume_multiplier'] = df['volume'] / df['volume_sma'].replace(0, np.nan)

    # Calculate intraday movements
    df['candle_range'] = ((df['high'] - df['low']) / df['open'] * 100)
    df['candle_body'] = ((df['close'] - df['open']) / df['open'] * 100)

    print(f"✅ Indicators calculated for {len(df):,} data points")
    return df


def analyze_price_patterns(df):
    """Analyze price movement patterns."""
    print("\n📈 PRICE PATTERN ANALYSIS")
    print("=" * 50)

    # Remove NaN values for analysis
    clean_df = df.dropna()

    # VWAP deviation analysis
    vwap_stats = clean_df['price_vwap_deviation'].describe()
    print(f"\nVWAP Deviation Statistics:")
    print(f"  Mean: {vwap_stats['mean']:.3f}%")
    print(f"  Std Dev: {vwap_stats['std']:.3f}%")
    print(f"  Min: {vwap_stats['min']:.3f}%")
    print(f"  Max: {vwap_stats['max']:.3f}%")
    print(f"  25th Percentile: {vwap_stats['25%']:.3f}%")
    print(f"  75th Percentile: {vwap_stats['75%']:.3f}%")

    # Count extreme deviations
    extreme_below = len(clean_df[clean_df['price_vwap_deviation'] <= -1.0])
    extreme_above = len(clean_df[clean_df['price_vwap_deviation'] >= 1.0])
    moderate_below = len(clean_df[clean_df['price_vwap_deviation'] <= -0.5])
    moderate_above = len(clean_df[clean_df['price_vwap_deviation'] >= 0.5])

    print(f"\nVWAP Deviation Frequency:")
    print(f"  ≤ -1.0%: {extreme_below:,} points ({extreme_below/len(clean_df)*100:.2f}%)")
    print(f"  ≤ -0.5%: {moderate_below:,} points ({moderate_below/len(clean_df)*100:.2f}%)")
    print(f"  ≥ +0.5%: {moderate_above:,} points ({moderate_above/len(clean_df)*100:.2f}%)")
    print(f"  ≥ +1.0%: {extreme_above:,} points ({extreme_above/len(clean_df)*100:.2f}%)")

    # Intraday range analysis
    range_stats = clean_df['candle_range'].describe()
    print(f"\nIntraday Range Statistics:")
    print(f"  Average Range: {range_stats['mean']:.3f}%")
    print(f"  Max Range: {range_stats['max']:.3f}%")
    print(f"  75th Percentile: {range_stats['75%']:.3f}%")


def analyze_volume_patterns(df):
    """Analyze volume patterns."""
    print("\n📊 VOLUME PATTERN ANALYSIS")
    print("=" * 50)

    # Remove NaN values
    clean_df = df.dropna()

    # Volume multiplier analysis
    vol_stats = clean_df['volume_multiplier'].describe()
    print(f"\nVolume Multiplier Statistics:")
    print(f"  Mean: {vol_stats['mean']:.2f}x")
    print(f"  Std Dev: {vol_stats['std']:.2f}x")
    print(f"  Min: {vol_stats['min']:.2f}x")
    print(f"  Max: {vol_stats['max']:.2f}x")
    print(f"  25th Percentile: {vol_stats['25%']:.2f}x")
    print(f"  75th Percentile: {vol_stats['75%']:.2f}x")

    # Count volume spikes
    high_volume_2x = len(clean_df[clean_df['volume_multiplier'] >= 2.0])
    high_volume_1_5x = len(clean_df[clean_df['volume_multiplier'] >= 1.5])
    high_volume_1_3x = len(clean_df[clean_df['volume_multiplier'] >= 1.3])
    high_volume_1_2x = len(clean_df[clean_df['volume_multiplier'] >= 1.2])

    print(f"\nVolume Spike Frequency:")
    print(f"  ≥ 2.0x: {high_volume_2x:,} points ({high_volume_2x/len(clean_df)*100:.2f}%)")
    print(f"  ≥ 1.5x: {high_volume_1_5x:,} points ({high_volume_1_5x/len(clean_df)*100:.2f}%)")
    print(f"  ≥ 1.3x: {high_volume_1_3x:,} points ({high_volume_1_3x/len(clean_df)*100:.2f}%)")
    print(f"  ≥ 1.2x: {high_volume_1_2x:,} points ({high_volume_1_2x/len(clean_df)*100:.2f}%)")


def find_trading_opportunities(df):
    """Find actual trading opportunities in the data."""
    print("\n🎯 FINDING TRADING OPPORTUNITIES")
    print("=" * 50)

    clean_df = df.dropna()

    # Test different parameter combinations
    scenarios = [
        {"vwap_thresh": -1.0, "vol_thresh": 1.5, "name": "Current Strategy"},
        {"vwap_thresh": -0.5, "vol_thresh": 1.3, "name": "Moderate Strategy"},
        {"vwap_thresh": -0.3, "vol_thresh": 1.2, "name": "Sensitive Strategy"},
        {"vwap_thresh": -0.7, "vol_thresh": 1.4, "name": "Balanced Strategy"},
        {"vwap_thresh": -0.4, "vol_thresh": 1.1, "name": "Aggressive Strategy"},
    ]

    opportunities = {}

    for scenario in scenarios:
        vwap_condition = clean_df['price_vwap_deviation'] <= scenario['vwap_thresh']
        volume_condition = clean_df['volume_multiplier'] >= scenario['vol_thresh']
        both_conditions = vwap_condition & volume_condition

        opportunities[scenario['name']] = {
            'vwap_thresh': scenario['vwap_thresh'],
            'vol_thresh': scenario['vol_thresh'],
            'vwap_signals': vwap_condition.sum(),
            'volume_signals': volume_condition.sum(),
            'combined_signals': both_conditions.sum(),
            'signal_frequency': both_conditions.sum() / len(clean_df) * 100,
            'avg_daily_signals': both_conditions.sum() / clean_df['timestamp'].dt.date.nunique()
        }

        print(f"\n{scenario['name']} (VWAP ≤ {scenario['vwap_thresh']}%, Vol ≥ {scenario['vol_thresh']}x):")
        print(f"  VWAP signals: {opportunities[scenario['name']]['vwap_signals']:,}")
        print(f"  Volume signals: {opportunities[scenario['name']]['volume_signals']:,}")
        print(f"  Combined signals: {opportunities[scenario['name']]['combined_signals']:,}")
        print(f"  Signal frequency: {opportunities[scenario['name']]['signal_frequency']:.3f}%")
        print(f"  Avg daily signals: {opportunities[scenario['name']]['avg_daily_signals']:.1f}")

    return opportunities


def design_optimal_strategy(df, opportunities):
    """Design optimal strategy parameters based on analysis."""
    print("\n🎨 DESIGNING OPTIMAL STRATEGY")
    print("=" * 50)

    # Find best performing scenario
    best_scenario = None
    best_score = 0

    for name, data in opportunities.items():
        # Score based on reasonable signal frequency (not too many, not too few)
        # Target: 1-5 signals per day on average
        signals_per_day = data['avg_daily_signals']

        if 1 <= signals_per_day <= 5:
            score = 10  # Ideal range
        elif 0.5 <= signals_per_day < 1:
            score = 8   # Acceptable but low
        elif 5 < signals_per_day <= 10:
            score = 7   # Acceptable but high
        else:
            score = 3   # Too high or too low

        print(f"{name}: {signals_per_day:.1f} signals/day (score: {score})")

        if score > best_score:
            best_score = score
            best_scenario = name

    print(f"\n🏆 Best Strategy: {best_scenario}")
    best_params = opportunities[best_scenario]

    # Additional analysis for optimal strategy
    clean_df = df.dropna()

    # Find optimal exit conditions
    # Analyze how price moves after VWAP mean reversion signals
    vwap_condition = clean_df['price_vwap_deviation'] <= best_params['vwap_thresh']
    volume_condition = clean_df['volume_multiplier'] >= best_params['vol_thresh']
    signal_points = clean_df[vwap_condition & volume_condition].copy()

    if len(signal_points) > 0:
        print(f"\nAnalyzing {len(signal_points)} signal points...")

        # Calculate forward returns (next 1, 2, 5, 10 candles)
        forward_returns = {}
        for periods in [1, 2, 5, 10, 20]:
            returns = []
            for idx in signal_points.index:
                try:
                    current_price = clean_df.loc[idx, 'close']
                    future_idx = idx + periods
                    if future_idx < len(clean_df):
                        future_price = clean_df.iloc[future_idx]['high']  # Best possible exit
                        ret = (future_price - current_price) / current_price * 100
                        returns.append(ret)
                except:
                    continue

            if returns:
                forward_returns[periods] = {
                    'avg_return': np.mean(returns),
                    'success_rate': sum(1 for r in returns if r > 0) / len(returns) * 100,
                    'max_return': max(returns),
                    'min_return': min(returns)
                }

        print(f"\nForward Return Analysis:")
        for periods, stats in forward_returns.items():
            print(f"  {periods} periods: {stats['avg_return']:.2f}% avg, {stats['success_rate']:.1f}% success")

    optimal_params = {
        'vwap_deviation_threshold': best_params['vwap_thresh'],
        'volume_multiplier_threshold': best_params['vol_thresh'],
        'expected_daily_signals': best_params['avg_daily_signals'],
        'total_signals_per_year': best_params['combined_signals'],
        'forward_returns': forward_returns if 'forward_returns' in locals() else {}
    }

    return optimal_params


def generate_strategy_recommendations(optimal_params, opportunities):
    """Generate final strategy recommendations."""
    print("\n🚀 STRATEGY RECOMMENDATIONS")
    print("=" * 80)

    vwap_thresh = optimal_params['vwap_deviation_threshold']
    vol_thresh = optimal_params['volume_multiplier_threshold']
    daily_signals = optimal_params['expected_daily_signals']

    print(f"📋 RECOMMENDED STRATEGY PARAMETERS:")
    print(f"   VWAP_DEVIATION_THRESHOLD={abs(vwap_thresh)}")
    print(f"   VOLUME_MULTIPLIER_THRESHOLD={vol_thresh}")

    print(f"\n📊 EXPECTED PERFORMANCE:")
    print(f"   Average Daily Signals: {daily_signals:.1f}")
    print(f"   Total Signals/Year: {optimal_params['total_signals_per_year']:,}")

    # Generate .env update
    env_update = f"""
# Add these optimized parameters to your .env file:
VWAP_DEVIATION_THRESHOLD={abs(vwap_thresh)}
VOLUME_MULTIPLIER_THRESHOLD={vol_thresh}
"""

    print(f"\n📝 ENV FILE UPDATE:")
    print(env_update)

    # Risk management recommendations
    if daily_signals > 3:
        print(f"⚠️  HIGH ACTIVITY: Consider increasing position sizing controls")
    elif daily_signals < 1:
        print(f"⚠️  LOW ACTIVITY: Consider loosening parameters or adding more symbols")

    print(f"\n✅ NEXT STEPS:")
    print(f"   1. Update .env file with recommended parameters")
    print(f"   2. Restart your APIs to pick up new parameters")
    print(f"   3. Run backtesting with new parameters")
    print(f"   4. Monitor live performance and adjust if needed")


if __name__ == "__main__":
    try:
        df, opportunities, optimal_params = analyze_market_data()
        print(f"\n🎉 Analysis completed successfully!")

    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()