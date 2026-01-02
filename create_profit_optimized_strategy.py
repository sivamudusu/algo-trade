#!/usr/bin/env python3
"""
Create a profit-maximized strategy based on comprehensive 2025 data analysis.
This script analyzes historical data to find the most profitable entry/exit conditions.
"""

import sys
import os
import numpy as np
import pandas as pd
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

def analyze_profit_patterns():
    """Analyze historical data to identify most profitable trading patterns."""
    print("💰 PROFIT-MAXIMIZED STRATEGY CREATION")
    print("=" * 80)

    # Initialize database
    print("🔧 Initializing database...")
    init_database()

    # Get full year of data
    service = MarketDataService()
    start_date = datetime(2025, 1, 1)
    end_date = datetime(2025, 12, 31)

    print(f"📈 Loading RELIANCE data from {start_date.date()} to {end_date.date()}")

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

    # Calculate technical indicators for analysis
    print("📊 Calculating technical indicators...")
    df = calculate_profit_indicators(df)

    # Analyze profit patterns
    print("🔍 Analyzing profit patterns...")
    profit_analysis = analyze_forward_returns(df)

    # Find optimal conditions
    print("🎯 Finding optimal entry conditions...")
    optimal_conditions = find_optimal_conditions(df, profit_analysis)

    # Generate strategy recommendations
    print("🚀 Generating strategy recommendations...")
    strategy_recommendations = generate_strategy_recommendations(optimal_conditions)

    return strategy_recommendations

def calculate_profit_indicators(df):
    """Calculate technical indicators needed for profit analysis."""
    print("  📈 Calculating VWAP...")
    df['vwap'] = calculate_vwap(df)

    print("  📊 Calculating volume indicators...")
    df['volume_sma_20'] = df['volume'].rolling(window=20).mean()
    df['volume_ratio'] = df['volume'] / df['volume_sma_20']

    print("  📉 Calculating price indicators...")
    df['price_change_pct'] = ((df['close'] - df['open']) / df['open']) * 100
    df['vwap_deviation_pct'] = ((df['close'] - df['vwap']) / df['vwap']) * 100
    df['high_low_range_pct'] = ((df['high'] - df['low']) / df['open']) * 100

    print("  🔄 Calculating momentum indicators...")
    df['price_momentum_5'] = df['close'].pct_change(5) * 100
    df['price_momentum_10'] = df['close'].pct_change(10) * 100

    # RSI-like indicator
    df['rsi_14'] = calculate_rsi(df['close'], 14)

    return df

def calculate_vwap(df):
    """Calculate VWAP indicator."""
    df['typical_price'] = (df['high'] + df['low'] + df['close']) / 3
    df['volume_price'] = df['typical_price'] * df['volume']

    vwap = df['volume_price'].rolling(window=20, min_periods=1).sum() / df['volume'].rolling(window=20, min_periods=1).sum()
    return vwap

def calculate_rsi(prices, window=14):
    """Calculate RSI indicator."""
    delta = prices.diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=window).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=window).mean()
    rs = gain / loss
    rsi = 100 - (100 / (1 + rs))
    return rsi

def analyze_forward_returns(df, forward_periods=[1, 3, 5, 10, 20]):
    """Analyze forward returns to identify profitable patterns."""
    print("  💹 Calculating forward returns...")

    results = {}

    for period in forward_periods:
        # Calculate forward returns
        forward_col = f'forward_return_{period}p'
        df[forward_col] = ((df['close'].shift(-period) - df['close']) / df['close']) * 100

        # Analyze conditions for positive returns
        positive_returns = df[df[forward_col] > 0]

        if len(positive_returns) > 0:
            results[period] = {
                'avg_positive_return': positive_returns[forward_col].mean(),
                'positive_return_rate': len(positive_returns) / len(df.dropna()) * 100,
                'max_return': positive_returns[forward_col].max(),
                'min_positive_return': positive_returns[forward_col].min(),
                'profitable_conditions': analyze_profitable_conditions(positive_returns, period)
            }

    return results

def analyze_profitable_conditions(profitable_df, period):
    """Analyze what conditions lead to profitable trades."""
    conditions = {}

    # VWAP deviation analysis
    vwap_devs = profitable_df['vwap_deviation_pct'].dropna()
    if len(vwap_devs) > 0:
        conditions['vwap_deviation'] = {
            'optimal_range': (vwap_devs.quantile(0.1), vwap_devs.quantile(0.9)),
            'most_profitable': vwap_devs.quantile([0.25, 0.75]).tolist(),
            'avg_deviation': vwap_devs.mean()
        }

    # Volume ratio analysis
    vol_ratios = profitable_df['volume_ratio'].dropna()
    if len(vol_ratios) > 0:
        conditions['volume_ratio'] = {
            'optimal_range': (vol_ratios.quantile(0.1), vol_ratios.quantile(0.9)),
            'most_profitable': vol_ratios.quantile([0.25, 0.75]).tolist(),
            'avg_ratio': vol_ratios.mean()
        }

    # RSI analysis
    rsi_values = profitable_df['rsi_14'].dropna()
    if len(rsi_values) > 0:
        conditions['rsi'] = {
            'optimal_range': (rsi_values.quantile(0.1), rsi_values.quantile(0.9)),
            'most_profitable': rsi_values.quantile([0.25, 0.75]).tolist(),
            'avg_rsi': rsi_values.mean()
        }

    # Time-based analysis
    profitable_df['hour'] = profitable_df['timestamp'].dt.hour
    hour_profits = profitable_df.groupby('hour')[f'forward_return_{period}p'].agg(['mean', 'count'])
    best_hours = hour_profits[hour_profits['count'] >= 10].sort_values('mean', ascending=False).head(3)

    conditions['time_patterns'] = {
        'best_hours': best_hours.index.tolist(),
        'hour_analysis': hour_profits.to_dict()
    }

    return conditions

def find_optimal_conditions(df, profit_analysis):
    """Find the optimal trading conditions based on profit analysis."""
    print("  🎯 Analyzing optimal entry conditions...")

    # Focus on 5-period forward returns (25 minutes ahead)
    best_period = 5
    if best_period not in profit_analysis:
        best_period = min(profit_analysis.keys())

    optimal_conditions = profit_analysis[best_period]['profitable_conditions']

    # Enhanced analysis for better conditions
    enhanced_conditions = {}

    # VWAP Conditions - Look for mean reversion opportunities
    vwap_range = optimal_conditions.get('vwap_deviation', {}).get('most_profitable', [-1.0, 1.0])
    enhanced_conditions['vwap_entry'] = {
        'oversold_threshold': min(-0.3, vwap_range[0]),  # Price below VWAP
        'overbought_threshold': max(0.3, vwap_range[1]),   # Price above VWAP
        'neutral_zone': (-0.2, 0.2)  # Avoid flat conditions
    }

    # Volume Conditions - Look for volume spikes
    vol_range = optimal_conditions.get('volume_ratio', {}).get('most_profitable', [1.2, 2.5])
    enhanced_conditions['volume_entry'] = {
        'min_volume_spike': max(1.3, vol_range[0]),
        'max_volume_spike': min(5.0, vol_range[1]),
        'optimal_range': (max(1.5, vol_range[0]), min(3.0, vol_range[1]))
    }

    # RSI Conditions - Look for oversold/overbought reversals
    rsi_range = optimal_conditions.get('rsi', {}).get('most_profitable', [35, 65])
    enhanced_conditions['rsi_entry'] = {
        'oversold_threshold': max(20, rsi_range[0] - 5),
        'overbought_threshold': min(80, rsi_range[1] + 5),
        'optimal_buy_range': (25, 40),
        'optimal_sell_range': (60, 75)
    }

    # Time Conditions - Focus on most profitable hours
    best_hours = optimal_conditions.get('time_patterns', {}).get('best_hours', [10, 11, 14])
    enhanced_conditions['time_entry'] = {
        'best_trading_hours': best_hours,
        'avoid_hours': [9, 15, 16]  # Market open/close volatility
    }

    return enhanced_conditions

def generate_strategy_recommendations(optimal_conditions):
    """Generate comprehensive strategy recommendations."""
    print("  🚀 Generating strategy recommendations...")

    recommendations = {
        'strategy_name': 'Profit-Optimized VWAP Mean Reversion',
        'description': 'Data-driven strategy optimized for maximum profit based on 2025 RELIANCE analysis',
        'parameters': {},
        'entry_conditions': {},
        'exit_conditions': {},
        'risk_management': {},
        'implementation': {}
    }

    # Strategy Parameters
    vwap_entry = optimal_conditions['vwap_entry']
    volume_entry = optimal_conditions['volume_entry']
    rsi_entry = optimal_conditions['rsi_entry']

    recommendations['parameters'] = {
        'VWAP_DEVIATION_THRESHOLD_BUY': abs(vwap_entry['oversold_threshold']),  # For buy signals
        'VWAP_DEVIATION_THRESHOLD_SELL': abs(vwap_entry['overbought_threshold']),  # For sell signals
        'VOLUME_MULTIPLIER_THRESHOLD': volume_entry['min_volume_spike'],
        'RSI_OVERSOLD_THRESHOLD': rsi_entry['oversold_threshold'],
        'RSI_OVERBOUGHT_THRESHOLD': rsi_entry['overbought_threshold'],
        'PROFIT_TARGET_PCT': 0.8,  # Target 0.8% profit
        'STOP_LOSS_PCT': 0.4,      # Risk 0.4% (2:1 reward ratio)
        'MAX_HOLDING_PERIOD': 10   # Max 10 periods (50 minutes)
    }

    # Entry Conditions
    recommendations['entry_conditions'] = {
        'buy_signal': [
            f"Price below VWAP by >= {recommendations['parameters']['VWAP_DEVIATION_THRESHOLD_BUY']}%",
            f"Volume >= {recommendations['parameters']['VOLUME_MULTIPLIER_THRESHOLD']}x average",
            f"RSI <= {recommendations['parameters']['RSI_OVERSOLD_THRESHOLD']} (oversold)",
            "Trading during optimal hours: 10-11 AM, 2-3 PM"
        ],
        'sell_signal': [
            f"Price above VWAP by >= {recommendations['parameters']['VWAP_DEVIATION_THRESHOLD_SELL']}%",
            f"Volume >= {recommendations['parameters']['VOLUME_MULTIPLIER_THRESHOLD']}x average",
            f"RSI >= {recommendations['parameters']['RSI_OVERBOUGHT_THRESHOLD']} (overbought)",
            "Trading during optimal hours: 10-11 AM, 2-3 PM"
        ]
    }

    # Exit Conditions
    recommendations['exit_conditions'] = {
        'profit_target': f"{recommendations['parameters']['PROFIT_TARGET_PCT']}% profit",
        'stop_loss': f"{recommendations['parameters']['STOP_LOSS_PCT']}% loss",
        'time_exit': f"Hold maximum {recommendations['parameters']['MAX_HOLDING_PERIOD']} periods",
        'mean_reversion_exit': "When price returns to within 0.1% of VWAP"
    }

    # Risk Management
    recommendations['risk_management'] = {
        'position_size': '2% of capital per trade',
        'max_concurrent_trades': 2,
        'daily_loss_limit': '4% of capital',
        'risk_reward_ratio': '1:2 (risk 0.4% to gain 0.8%)'
    }

    return recommendations

def print_strategy_recommendations(recommendations):
    """Print comprehensive strategy recommendations."""
    print(f"\n{'='*80}")
    print(f"🏆 {recommendations['strategy_name'].upper()}")
    print('='*80)

    print(f"\n📋 DESCRIPTION:")
    print(f"   {recommendations['description']}")

    print(f"\n⚙️  OPTIMIZED PARAMETERS:")
    for param, value in recommendations['parameters'].items():
        print(f"   {param} = {value}")

    print(f"\n🎯 ENTRY CONDITIONS:")
    print(f"\n   📈 BUY SIGNALS:")
    for condition in recommendations['entry_conditions']['buy_signal']:
        print(f"      ✓ {condition}")

    print(f"\n   📉 SELL SIGNALS:")
    for condition in recommendations['entry_conditions']['sell_signal']:
        print(f"      ✓ {condition}")

    print(f"\n🚪 EXIT CONDITIONS:")
    for exit_type, condition in recommendations['exit_conditions'].items():
        print(f"   ✓ {exit_type.replace('_', ' ').title()}: {condition}")

    print(f"\n🛡️  RISK MANAGEMENT:")
    for risk_type, rule in recommendations['risk_management'].items():
        print(f"   ✓ {risk_type.replace('_', ' ').title()}: {rule}")

    print(f"\n📝 IMPLEMENTATION RECOMMENDATIONS:")
    print(f"   1. Update strategy parameters in .env file")
    print(f"   2. Implement RSI indicator in strategy")
    print(f"   3. Add time-based filtering")
    print(f"   4. Implement profit target and stop loss logic")
    print(f"   5. Add position sizing based on volatility")

    # Generate .env update
    print(f"\n🔧 .ENV FILE UPDATES:")
    print(f"   # Profit-Optimized Strategy Parameters")
    for param, value in recommendations['parameters'].items():
        if isinstance(value, float):
            print(f"   {param}={value:.2f}")
        else:
            print(f"   {param}={value}")

if __name__ == "__main__":
    try:
        print("🚀 Starting profit optimization analysis...")
        strategy_recommendations = analyze_profit_patterns()

        if strategy_recommendations:
            print_strategy_recommendations(strategy_recommendations)
            print(f"\n🎉 Profit-optimized strategy created successfully!")
        else:
            print(f"❌ Failed to generate strategy recommendations")

    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()