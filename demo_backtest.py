#!/usr/bin/env python3
"""
Demo Script for Backtesting Engine.

This script demonstrates the complete backtesting pipeline:
1. Load historical data
2. Run strategy simulation
3. Calculate performance metrics
4. Generate comprehensive report

Usage:
    python demo_backtest.py
"""

import os
import sys
from pathlib import Path
from datetime import date, timedelta
from decimal import Decimal

# Add project root to Python path
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

# Set up database path
os.environ.setdefault('DATABASE_URL', f'sqlite:///{project_root}/data/backtest_demo.db')

from apps.backtest.backtest_engine import BacktestEngine
from core.database import db_manager
from core.market_data.market_data_service import MarketDataService


def setup_demo_data():
    """Setup demo market data for backtesting."""
    print("Setting up demo data...")

    # Initialize database
    db_manager.initialize()
    db_manager.create_tables()

    # Create market data service
    market_service = MarketDataService()

    # Try to fetch some recent data for a popular NSE stock
    symbol = "RELIANCE.NS"
    end_date = date.today()
    start_date = end_date - timedelta(days=30)  # Last 30 days

    print(f"Fetching data for {symbol} from {start_date} to {end_date}")

    try:
        # Attempt to fetch and store data
        market_service.fetch_and_store_data(symbol, start_date.isoformat(), end_date.isoformat())
        print("✅ Data fetch completed")
        return True
    except Exception as e:
        print(f"❌ Data fetch failed: {e}")
        print("Will use mock data for demo")
        return False


def create_mock_data():
    """Create mock market data for demonstration."""
    import pandas as pd
    from datetime import datetime

    print("Creating mock market data...")

    # Create 5 days of 5-minute data
    start_time = datetime(2024, 1, 15, 9, 30)  # 9:30 AM
    end_time = datetime(2024, 1, 19, 15, 30)   # 3:30 PM

    # Generate timestamps for market hours (9:30 AM - 3:30 PM)
    timestamps = []
    current = start_time

    while current <= end_time:
        # Only add timestamps during market hours
        if 9.5 <= current.hour + current.minute/60 <= 15.5:
            timestamps.append(current)

        current += timedelta(minutes=5)

        # Skip to next day at 3:35 PM
        if current.hour == 15 and current.minute > 30:
            current = current.replace(hour=9, minute=30) + timedelta(days=1)

    # Generate realistic OHLCV data
    data = []
    base_price = 2500.0  # Base price for Reliance

    for i, timestamp in enumerate(timestamps):
        # Add some trend and noise
        trend = (i % 100) * 0.1  # Small trend within each day
        noise = (i % 7) * 2 - 6   # Random-ish noise

        price = base_price + trend + noise
        open_price = price
        high_price = price + abs(noise) * 0.5
        low_price = price - abs(noise) * 0.5
        close_price = price + noise * 0.3
        volume = 10000 + (i % 10) * 1000

        data.append({
            'timestamp': timestamp,
            'open': round(open_price, 2),
            'high': round(high_price, 2),
            'low': round(low_price, 2),
            'close': round(close_price, 2),
            'volume': volume
        })

    print(f"Created {len(data)} candles of mock data")
    return pd.DataFrame(data)


def run_backtest_demo():
    """Run a complete backtesting demonstration."""
    print("\n" + "="*60)
    print("🚀 BACKTESTING DEMO - VWAP MEAN REVERSION STRATEGY")
    print("="*60)

    # Setup parameters
    initial_capital = Decimal('100000.00')  # ₹1 Lakh
    symbol = "RELIANCE.NS"
    end_date = date.today()
    start_date = end_date - timedelta(days=7)  # Last week

    print(f"\nBacktest Parameters:")
    print(f"  Strategy: VWAP Mean Reversion")
    print(f"  Symbol: {symbol}")
    print(f"  Period: {start_date} to {end_date}")
    print(f"  Capital: ₹{initial_capital:,}")
    print(f"  Timeframe: 5 minutes")

    try:
        # Create backtest engine
        print("\n📊 Initializing Backtesting Engine...")
        engine = BacktestEngine(
            initial_capital=initial_capital,
            symbol=symbol,
            start_date=start_date.isoformat(),
            end_date=end_date.isoformat(),
            timeframe='5m'
        )

        # Check if we can get real data
        try:
            print("Attempting to load historical data...")
            engine._load_historical_data()
            print("✅ Historical data loaded successfully")
        except Exception as e:
            print(f"❌ Could not load historical data: {e}")
            print("📝 Using mock data for demonstration...")

            # Use mock data - override the loading step
            mock_data = create_mock_data()
            engine.backtest_data = mock_data
            engine.results['backtest_info'] = {
                'symbol': symbol,
                'start_date': str(mock_data.iloc[0]['timestamp']),
                'end_date': str(mock_data.iloc[-1]['timestamp']),
                'timeframe': '5m',
                'total_candles': len(mock_data),
                'initial_capital': float(initial_capital),
                'strategy': 'VWAPMeanReversionStrategy',
                'data_source': 'mock'
            }

            # Mock the data loading process by patching the method
            def mock_load_data():
                pass

            engine._load_historical_data = mock_load_data

        # Run the backtest
        print("\n🔄 Running Backtest Simulation...")
        results = engine.run_backtest()

        # Display results
        print("\n📈 BACKTEST RESULTS")
        print("-" * 40)

        if 'error' in results:
            print(f"❌ Backtest failed: {results['error']}")
            return

        # Basic info
        info = results.get('backtest_info', {})
        print(f"📊 Data Period: {info.get('start_date', 'N/A')} to {info.get('end_date', 'N/A')}")
        print(f"📊 Total Candles: {info.get('total_candles', 0)}")
        print(f"📊 Strategy: {info.get('strategy', 'N/A')}")

        # Performance summary
        metrics = results.get('performance_metrics', {})
        final_capital = results.get('final_capital', initial_capital)
        total_pnl = float(final_capital) - float(initial_capital)
        total_return = (total_pnl / float(initial_capital)) * 100

        print(f"\n💰 FINANCIAL PERFORMANCE")
        print(f"   Starting Capital: ₹{initial_capital:,}")
        print(f"   Ending Capital:   ₹{final_capital:,}")
        print(f"   Total P&L:        ₹{total_pnl:,.2f}")
        print(f"   Total Return:     {total_return:+.2f}%")

        # Trading statistics
        total_trades = results.get('total_trades', 0)
        win_rate = metrics.get('win_rate', 0) * 100
        profit_factor = metrics.get('profit_factor', 0)

        print(f"\n📊 TRADING STATISTICS")
        print(f"   Total Trades:     {total_trades}")
        print(f"   Winning Trades:   {metrics.get('winning_trades', 0)}")
        print(f"   Losing Trades:    {metrics.get('losing_trades', 0)}")
        print(f"   Win Rate:         {win_rate:.1f}%")
        print(f"   Profit Factor:    {profit_factor:.2f}")
        print(f"   Expectancy:       ₹{metrics.get('expectancy', 0):.2f}")

        # Risk metrics
        max_drawdown = metrics.get('max_drawdown', 0) * 100
        volatility = metrics.get('volatility', 0) * 100
        sharpe_ratio = metrics.get('sharpe_ratio', 0)

        print(f"\n⚠️  RISK ANALYSIS")
        print(f"   Max Drawdown:     {max_drawdown:.2f}%")
        print(f"   Volatility:       {volatility:.2f}%")
        print(f"   Sharpe Ratio:     {sharpe_ratio:.2f}")

        # Trade breakdown
        trades = results.get('trades', [])
        if trades:
            print(f"\n🔄 TRADE DETAILS")
            for i, trade in enumerate(trades[:5], 1):  # Show first 5 trades
                trade_type = trade.get('type', 'UNKNOWN')
                timestamp = trade.get('timestamp', 'N/A')
                price = trade.get('price', 0)
                quantity = trade.get('quantity', 0)
                amount = trade.get('net_amount', 0)

                print(f"   Trade {i}: {trade_type} {quantity} @ ₹{price:.2f} = ₹{amount:,.2f}")

            if len(trades) > 5:
                print(f"   ... and {len(trades) - 5} more trades")

        # Risk compliance
        risk_summary = results.get('risk_summary', {})
        if risk_summary:
            print(f"\n🛡️  RISK COMPLIANCE")
            daily_summary = risk_summary.get('daily_summary', {})
            print(f"   Daily Trades:     {daily_summary.get('trades_taken', 0)}")
            print(f"   Daily P&L:        ₹{daily_summary.get('total_pnl', 0):,.2f}")
            print(f"   Risk Limit:       {'✅ OK' if not daily_summary.get('daily_limit_breached', False) else '❌ BREACHED'}")

        # Summary assessment
        print(f"\n🎯 STRATEGY ASSESSMENT")
        if total_return > 0:
            if win_rate > 50 and profit_factor > 1:
                print("   ✅ Strategy shows positive performance")
            else:
                print("   ⚠️  Strategy profitable but needs optimization")
        else:
            print("   ❌ Strategy shows losses - review parameters")

        if max_drawdown < 5:
            print("   ✅ Low risk profile")
        elif max_drawdown < 10:
            print("   ⚠️  Moderate risk profile")
        else:
            print("   ❌ High risk profile")

        # Save detailed results
        print(f"\n💾 Full results available in engine.results")

        return results

    except Exception as e:
        print(f"\n❌ Backtest failed: {e}")
        import traceback
        traceback.print_exc()
        return None


def main():
    """Main demo function."""
    print("🏦 ALGORITHMIC TRADING BACKTESTING DEMO")
    print("🎯 Testing VWAP Mean Reversion Strategy")
    print()

    # Setup
    has_real_data = setup_demo_data()

    # Run backtest
    results = run_backtest_demo()

    if results:
        print("\n✅ Demo completed successfully!")
        print("\n📚 Next Steps:")
        print("   1. Analyze detailed results")
        print("   2. Optimize strategy parameters")
        print("   3. Test different market conditions")
        print("   4. Implement paper trading")
    else:
        print("\n❌ Demo failed - check error messages above")

    print("\n🚀 Happy Trading! 📈")


if __name__ == "__main__":
    main()