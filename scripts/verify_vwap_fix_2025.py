#!/usr/bin/env python3
"""
Verification script for WIPRO 2025 backtest with Profit-Optimized VWAP Strategy.
Used to verify that Decimal/Float type mismatches are resolved.
"""

import sys
import os
from datetime import datetime
from decimal import Decimal
import logging
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from core.strategy.profit_optimized_vwap_strategy import ProfitOptimizedVWAPStrategy, ProfitOptimizedConfig
from apps.backtest.backtest_engine import BacktestEngine
from core.market_data.market_data_service import MarketDataService
from core.database import init_database

# Setup logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def run_verification():
    """Run backtest for WIPRO 2025 to verify fixes."""
    print("🧪 VERIFYING DECIMAL/FLOAT TYPE MISMATCH FIX")
    print("=" * 80)

    # Initialize database
    init_database()

    # Configuration
    symbol = "HDFCBANK"  # Trying both WIPRO and WIPRO.NS if needed
    start_date = "2025-01-01"
    end_date = "2025-12-31"
    
    # Initialize strategy
    config = ProfitOptimizedConfig()
    strategy = ProfitOptimizedVWAPStrategy(config=config)
    
    # Initialize engine
    engine = BacktestEngine(
        strategy=strategy,
        initial_capital=Decimal('100000.00'),
        symbol=symbol,
        start_date=start_date,
        end_date=end_date,
        timeframe='5m'
    )
    
    print(f"🚀 Starting backtest for {symbol} from {start_date} to {end_date}...")
    
    try:
        results = engine.run_backtest()
        
        print("\n" + "=" * 80)
        print("✅ BACKTEST COMPLETED SUCCESSFULLY")
        print("=" * 80)
        
        summary = engine.get_results_summary()
        print(f"  Symbol: {summary.get('symbol', symbol)}")
        print(f"  Total Trades: {summary.get('total_trades', 0)}")
        print(f"  Net PnL: {summary.get('net_pnl', 0):.2f}")
        print(f"  Final Capital: {summary.get('final_capital', 0):.2f}")
        print(f"  Win Rate: {summary.get('win_rate', 0):.2f}%")
        
        # Breakdown exit reasons
        exit_reasons = {}
        for trade in results.get('trades', []):
            reason = trade.get('reason', 'unknown')
            exit_reasons[reason] = exit_reasons.get(reason, 0) + 1
            
        print("\n  Exit Reasons:")
        for reason, count in exit_reasons.items():
            print(f"    - {reason}: {count}")
        
    except TypeError as e:
        print("\n" + "!" * 80)
        print(f"❌ TYPE ERROR DETECTED: {e}")
        print("!" * 80)
        sys.exit(1)
    except NameError as e:
        print("\n" + "!" * 80)
        print(f"❌ NAME ERROR DETECTED: {e}")
        print("!" * 80)
        sys.exit(1)
    except Exception as e:
        print("\n" + "!" * 80)
        print(f"❌ UNEXPECTED ERROR: {e}")
        import traceback
        traceback.print_exc()
        print("!" * 80)
        sys.exit(1)

if __name__ == "__main__":
    run_verification()
