#!/usr/bin/env python3
"""
Test script for the Profit-Optimized VWAP Strategy.
This script tests the new strategy against historical data and compares performance.
"""

import sys
import os
from datetime import datetime, timedelta
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core.strategy.profit_optimized_vwap_strategy import ProfitOptimizedVWAPStrategy, ProfitOptimizedConfig
from core.strategy.vwap_mean_reversion import VWAPMeanReversionStrategy
from core.market_data.market_data_service import MarketDataService
from core.models.market_data import MarketData
from core.database import init_database

def test_profit_optimized_strategy():
    """Test the profit-optimized strategy against historical data."""
    print("🧪 TESTING PROFIT-OPTIMIZED STRATEGY")
    print("=" * 80)

    # Initialize database
    print("🔧 Initializing database...")
    init_database()

    # Test both strategies on the same data
    print("📊 Setting up strategies for comparison...")

    # Original strategy
    original_strategy = VWAPMeanReversionStrategy(volume_sma_period=20)

    # New profit-optimized strategy
    profit_config = ProfitOptimizedConfig()
    profit_strategy = ProfitOptimizedVWAPStrategy(config=profit_config)

    # Get test data (last 2 weeks for faster testing)
    service = MarketDataService()
    end_date = datetime.now()
    start_date = end_date - timedelta(days=14)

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

    # Test both strategies
    print("\n" + "="*80)
    print("🔄 TESTING STRATEGIES")
    print("="*80)

    # Test original strategy
    print("\n📊 Testing Original VWAP Strategy...")
    original_results = test_strategy_performance(original_strategy, df, "Original VWAP")

    # Test profit-optimized strategy
    print("\n💰 Testing Profit-Optimized Strategy...")
    profit_results = test_strategy_performance(profit_strategy, df, "Profit-Optimized")

    # Compare results
    print("\n" + "="*80)
    print("📈 STRATEGY COMPARISON")
    print("="*80)
    compare_strategies(original_results, profit_results)

    return original_results, profit_results

def test_strategy_performance(strategy, df, strategy_name):
    """Test a strategy's performance on historical data."""
    print(f"  🔄 Processing {len(df)} data points...")

    signals = []
    warmup_count = 25

    # Warm up strategy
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

    # Activate strategy
    activation_result = strategy.activate_strategy()
    print(f"  Strategy activation: {activation_result['success']}")

    if not activation_result['success']:
        return {
            'strategy_name': strategy_name,
            'success': False,
            'error': activation_result['message']
        }

    # Process remaining data
    remaining_df = df.iloc[warmup_count:]
    signal_count = 0
    buy_signals = 0
    sell_signals = 0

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

        result = strategy.process_market_data(market_data)
        signal = result.get('signal', {})

        # Handle both old dict format and new Signal object
        if hasattr(signal, 'signal_type'):
            signal_type = signal.signal_type
        else:
            signal_type = signal.get('signal_type')

        # Check for actual signals
        if signal_type and signal_type != "NO_SIGNAL":
            signal_count += 1

            if signal_type == "BUY":
                buy_signals += 1
            elif signal_type == "SELL":
                sell_signals += 1

            # Extract signal data
            if hasattr(signal, 'signal_type'):
                # New Signal object format
                signals.append({
                    'timestamp': row['timestamp'],
                    'signal_type': signal.signal_type,
                    'price': row['close'],
                    'confidence': signal.confidence,
                    'conditions': signal.current_conditions,
                    'reasoning': signal.reasoning
                })
            else:
                # Old dict format
                signals.append({
                    'timestamp': row['timestamp'],
                    'signal_type': signal_type,
                    'price': row['close'],
                    'confidence': signal.get('confidence', 0),
                    'conditions': signal.get('current_conditions', {}),
                    'reasoning': signal.get('reasoning', [])
                })

        # Progress update
        if (i + 1) % 1000 == 0:
            print(f"    Processed {i + 1:,}/{len(remaining_df):,} points... Signals: {signal_count}")

    # Calculate performance metrics
    total_points = len(remaining_df)
    trading_days = remaining_df['timestamp'].dt.date.nunique()

    results = {
        'strategy_name': strategy_name,
        'success': True,
        'data_stats': {
            'total_points': total_points,
            'trading_days': trading_days,
            'warmup_points': warmup_count
        },
        'signal_stats': {
            'total_signals': signal_count,
            'buy_signals': buy_signals,
            'sell_signals': sell_signals,
            'signals_per_day': signal_count / trading_days if trading_days > 0 else 0,
            'signal_frequency': signal_count / total_points * 100 if total_points > 0 else 0
        },
        'signals': signals[:10] if signals else [],  # Keep first 10 signals as examples
        'strategy_status': strategy.get_strategy_status() if hasattr(strategy, 'get_strategy_status') else {}
    }

    # Print results
    print(f"\n  📊 {strategy_name} RESULTS:")
    print(f"    Total Signals: {signal_count:,}")
    print(f"    Buy Signals: {buy_signals:,}")
    print(f"    Sell Signals: {sell_signals:,}")
    print(f"    Signals per Day: {results['signal_stats']['signals_per_day']:.2f}")
    print(f"    Signal Frequency: {results['signal_stats']['signal_frequency']:.3f}%")

    if signals:
        print(f"\n  🎯 SAMPLE SIGNALS:")
        for i, sig in enumerate(signals[:3]):
            print(f"    {i+1}. {sig['timestamp']} - {sig['signal_type']} at ₹{sig['price']:.2f}")
            if 'confidence' in sig:
                print(f"       Confidence: {sig['confidence']:.2f}")

    return results

def compare_strategies(original_results, profit_results):
    """Compare the performance of both strategies."""
    if not original_results.get('success') or not profit_results.get('success'):
        print("❌ Cannot compare - one or both strategies failed")
        return

    print(f"\n📋 PERFORMANCE COMPARISON:")
    print(f"{'Metric':<25} {'Original':<15} {'Profit-Opt':<15} {'Improvement':<15}")
    print("-" * 70)

    # Signal frequency comparison
    orig_freq = original_results['signal_stats']['signal_frequency']
    profit_freq = profit_results['signal_stats']['signal_frequency']
    freq_improvement = ((profit_freq - orig_freq) / orig_freq * 100) if orig_freq > 0 else 0

    print(f"{'Signal Frequency':<25} {orig_freq:<15.3f}% {profit_freq:<15.3f}% {freq_improvement:<15.1f}%")

    # Signals per day
    orig_per_day = original_results['signal_stats']['signals_per_day']
    profit_per_day = profit_results['signal_stats']['signals_per_day']
    day_improvement = ((profit_per_day - orig_per_day) / orig_per_day * 100) if orig_per_day > 0 else 0

    print(f"{'Signals Per Day':<25} {orig_per_day:<15.2f} {profit_per_day:<15.2f} {day_improvement:<15.1f}%")

    # Total signals
    orig_total = original_results['signal_stats']['total_signals']
    profit_total = profit_results['signal_stats']['total_signals']
    total_improvement = ((profit_total - orig_total) / orig_total * 100) if orig_total > 0 else 0

    print(f"{'Total Signals':<25} {orig_total:<15,} {profit_total:<15,} {total_improvement:<15.1f}%")

    # Signal distribution
    print(f"\n📊 SIGNAL DISTRIBUTION:")
    print(f"{'Strategy':<20} {'Buy Signals':<15} {'Sell Signals':<15} {'Buy/Sell Ratio':<15}")
    print("-" * 65)

    orig_buy = original_results['signal_stats']['buy_signals']
    orig_sell = original_results['signal_stats']['sell_signals']
    orig_ratio = orig_buy / orig_sell if orig_sell > 0 else float('inf')

    profit_buy = profit_results['signal_stats']['buy_signals']
    profit_sell = profit_results['signal_stats']['sell_signals']
    profit_ratio = profit_buy / profit_sell if profit_sell > 0 else float('inf')

    print(f"{'Original':<20} {orig_buy:<15,} {orig_sell:<15,} {orig_ratio:<15.2f}")
    print(f"{'Profit-Optimized':<20} {profit_buy:<15,} {profit_sell:<15,} {profit_ratio:<15.2f}")

    # Recommendations
    print(f"\n🎯 ANALYSIS:")
    if orig_freq > 0:
        if profit_freq > orig_freq * 1.5:
            print(f"  ✅ Profit-optimized strategy generates {profit_freq/orig_freq:.1f}x more signals")
        elif profit_freq > orig_freq:
            print(f"  ✅ Profit-optimized strategy generates more signals (+{freq_improvement:.1f}%)")
        else:
            print(f"  ⚠️  Profit-optimized strategy generates fewer signals ({freq_improvement:.1f}%)")
    else:
        print(f"  🚀 BREAKTHROUGH: Original strategy generated 0 signals, profit-optimized generated {profit_total} signals!")
        print(f"  📊 Signal frequency: {profit_freq:.3f}% vs 0% (infinite improvement)")

    if profit_per_day >= 1 and profit_per_day <= 5:
        print(f"  ✅ Optimal signal frequency: {profit_per_day:.1f} signals/day")
    elif profit_per_day > 5:
        print(f"  ⚠️  High signal frequency: {profit_per_day:.1f} signals/day - may need refinement")
    else:
        print(f"  ⚠️  Low signal frequency: {profit_per_day:.1f} signals/day - may miss opportunities")

    # Strategy parameter comparison
    if 'strategy_status' in profit_results and profit_results['strategy_status']:
        print(f"\n⚙️  PROFIT-OPTIMIZED PARAMETERS:")
        config = profit_results['strategy_status'].get('configuration', {})
        for param, value in config.items():
            print(f"  {param}: {value}")

def simulate_trades(signals_results):
    """Simulate actual trades based on signals (simplified)."""
    # This is a placeholder for more sophisticated trade simulation
    # In a full implementation, this would:
    # 1. Execute trades based on signals
    # 2. Calculate actual P&L
    # 3. Account for slippage and fees
    # 4. Track maximum drawdown
    # 5. Calculate Sharpe ratio and other metrics
    pass

if __name__ == "__main__":
    try:
        print("🚀 Starting profit-optimized strategy testing...")
        original_results, profit_results = test_profit_optimized_strategy()

        print(f"\n🎉 Strategy testing completed successfully!")

        # Optional: Save results for further analysis
        if original_results and profit_results:
            print(f"\n💾 Results available for further analysis")

    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()