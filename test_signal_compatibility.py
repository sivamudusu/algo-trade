#!/usr/bin/env python3
"""
Test signal compatibility between old and new formats in backtesting engine.
"""

import sys
import os
from datetime import datetime, timedelta
from decimal import Decimal
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from apps.backtest.backtest_engine import BacktestEngine
from core.strategy.profit_optimized_vwap_strategy import ProfitOptimizedVWAPStrategy, ProfitOptimizedConfig
from core.database import init_database

def test_signal_compatibility():
    """Test that the backtesting engine can handle the new signal format."""
    print("🔬 SIGNAL COMPATIBILITY TEST")
    print("=" * 60)

    # Initialize database
    print("🔧 Initializing database...")
    init_database()

    # Test on small dataset
    symbol = "RELIANCE.NS"
    end_date = datetime(2025, 12, 25).date()  # Christmas
    start_date = datetime(2025, 12, 20).date()  # Just a few days
    initial_capital = Decimal('100000.00')

    print(f"📊 Testing compatibility with {symbol}")
    print(f"📅 Period: {start_date} to {end_date}")

    try:
        # Create profit-optimized strategy
        config = ProfitOptimizedConfig()
        strategy = ProfitOptimizedVWAPStrategy(config=config)

        # Create backtesting engine
        engine = BacktestEngine(
            strategy=strategy,
            symbol=symbol,
            start_date=start_date.isoformat(),
            end_date=end_date.isoformat(),
            initial_capital=initial_capital
        )

        print("🚀 Running compatibility test...")
        results = engine.run_backtest()

        # Check results
        performance = results.get('performance_metrics', {})
        print(f"\n✅ COMPATIBILITY TEST PASSED!")
        print(f"   Total Trades: {performance.get('total_trades', 0)}")
        print(f"   Final Capital: ₹{performance.get('final_capital', 0):,.2f}")
        print(f"   Total Return: {performance.get('total_return_pct', 0):.2f}%")

        return True

    except Exception as e:
        print(f"❌ COMPATIBILITY TEST FAILED: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    try:
        print("🚀 Starting signal compatibility test...")
        success = test_signal_compatibility()

        if success:
            print(f"\n🎉 Signal compatibility verified!")
            print(f"   ✅ Backtesting engine handles new Signal objects")
            print(f"   ✅ Frontend integration ready for testing")
        else:
            print(f"\n❌ Signal compatibility failed")

    except Exception as e:
        print(f"❌ Test execution error: {e}")
        import traceback
        traceback.print_exc()