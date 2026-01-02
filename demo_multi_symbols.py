#!/usr/bin/env python3
"""
Demo script showing multi-symbol testing capabilities.

This script demonstrates how the trading system now supports:
- NIFTY50 Index alongside individual stocks
- Multiple symbol testing for better strategy validation
- Enhanced Upstox provider with comprehensive symbol mapping
"""

import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from datetime import datetime, timedelta
from decimal import Decimal
from core.market_data.upstox_provider import UpstoxDataProvider
from core.strategy import VWAPMeanReversionStrategy
from core.models.market_data import MarketData


def demonstrate_symbol_mapping():
    """Show the enhanced symbol mapping capabilities."""
    print("🔗 Enhanced Symbol Mapping Capabilities")
    print("=" * 50)

    provider = UpstoxDataProvider()

    # Get all supported symbols
    symbols = provider.get_popular_nse_stocks()
    print(f"📊 Total symbols supported: {len(symbols)}")
    print("\nSymbol → Upstox Instrument Key Mapping:")

    for symbol in symbols:
        instrument_key = provider._resolve_instrument_key(symbol)
        symbol_type = "INDEX" if "INDEX" in instrument_key else "EQUITY"
        print(f"  {symbol:<12} → {instrument_key:<30} [{symbol_type}]")

    print(f"\n✅ NIFTY50 Index is now supported for broader market testing!")


def demonstrate_multi_symbol_strategy_testing():
    """Show strategy testing with multiple symbols."""
    print("\n📈 Multi-Symbol Strategy Testing")
    print("=" * 50)

    # Test symbols including the new NIFTY50
    test_symbols = ['NIFTY50', 'RELIANCE', 'TCS', 'HDFCBANK', 'INFY']

    print(f"Testing strategy with {len(test_symbols)} symbols: {', '.join(test_symbols)}")

    results_summary = {}

    for symbol in test_symbols:
        print(f"\n🧪 Testing {symbol}...")

        # Create strategy instance for this symbol
        strategy = VWAPMeanReversionStrategy(volume_sma_period=3)

        # Generate sample data for this symbol
        base_time = datetime(2024, 1, 15, 9, 30)

        # Different base prices for realism
        base_prices = {
            'NIFTY50': Decimal("18000.00"),    # Index level
            'RELIANCE': Decimal("2500.00"),     # High-priced stock
            'TCS': Decimal("3500.00"),          # High-priced stock
            'HDFCBANK': Decimal("1500.00"),     # Mid-priced stock
            'INFY': Decimal("1400.00")          # Mid-priced stock
        }

        base_price = base_prices.get(symbol, Decimal("1000.00"))
        processed_count = 0
        signals_generated = 0

        # Process 5 data points
        for i in range(5):
            timestamp = base_time + timedelta(minutes=5 * i)

            # Create market data
            market_data = MarketData(
                symbol=symbol,
                timestamp=timestamp,
                timeframe='5m',
                open=base_price + Decimal(str(i * 2)),
                high=base_price + Decimal(str(i * 2 + 5)),
                low=base_price + Decimal(str(i * 2 - 3)),
                close=base_price + Decimal(str(i * 2 + 2)),
                volume=10000 + i * 1000
            )

            # Process through strategy
            result = strategy.process_market_data(market_data)
            processed_count += 1

            if result['signal']['signal_type'].value != 'NO_SIGNAL':
                signals_generated += 1

        # Activate strategy after sufficient data
        activation_result = strategy.activate_strategy()

        results_summary[symbol] = {
            'processed': processed_count,
            'signals': signals_generated,
            'activation_success': activation_result['success'],
            'indicators_ready': strategy.indicator_manager.is_ready_for_signals()
        }

        print(f"   ✅ Processed: {processed_count} data points")
        print(f"   📊 Indicators ready: {results_summary[symbol]['indicators_ready']}")
        print(f"   🚀 Strategy activation: {'Success' if activation_result['success'] else 'Failed'}")

    # Summary
    print(f"\n📋 Multi-Symbol Testing Summary")
    print("-" * 40)
    successful_symbols = sum(1 for r in results_summary.values() if r['activation_success'])
    print(f"Symbols processed successfully: {successful_symbols}/{len(test_symbols)}")

    for symbol, result in results_summary.items():
        status = "✅" if result['activation_success'] else "❌"
        print(f"  {status} {symbol}: {result['processed']} data points, indicators ready: {result['indicators_ready']}")


def demonstrate_testing_improvements():
    """Show the improvements in test coverage."""
    print(f"\n🧪 Testing Infrastructure Improvements")
    print("=" * 50)

    improvements = [
        "✅ Added NIFTY50 Index support for market-wide testing",
        "✅ Expanded Upstox provider with 15+ symbol mappings",
        "✅ Created multi-symbol test fixtures for comprehensive testing",
        "✅ Added symbol-specific market data generation",
        "✅ Enhanced test coverage across different asset classes",
        "✅ Strategy validation across Index + Individual stocks",
        "✅ Realistic price levels for different symbols"
    ]

    for improvement in improvements:
        print(f"  {improvement}")

    print(f"\n📊 Before: Testing with just RELIANCE")
    print(f"📊 After: Testing with NIFTY50 + 4 major stocks across sectors")
    print(f"🎯 Result: More robust strategy validation and better test coverage!")


if __name__ == "__main__":
    print("🚀 Multi-Symbol Trading System Demo")
    print("=" * 60)

    demonstrate_symbol_mapping()
    demonstrate_multi_symbol_strategy_testing()
    demonstrate_testing_improvements()

    print(f"\n🎉 Demo completed successfully!")
    print(f"📝 The trading system now supports comprehensive multi-symbol testing")
    print(f"   including NIFTY50 Index for broader market analysis.")