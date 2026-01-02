#!/usr/bin/env python3
"""
VWAP Mean Reversion Strategy Demo.

Demonstrates the strategy engine with sample market data.
Shows indicator calculations and signal generation.
"""

import sys
from datetime import datetime, timedelta
from decimal import Decimal

from core.strategy import VWAPMeanReversionStrategy
from core.models.market_data import MarketData
from core.indicators import IndicatorManager
from core.market_data import MarketDataService


def create_sample_data():
    """Create sample market data for demonstration."""
    print("📊 Creating sample market data...")

    base_time = datetime(2024, 1, 15, 9, 30)  # Market open
    base_price = Decimal('1000.00')

    market_data = []

    # Simulate price movement that creates VWAP mean reversion opportunities
    price_movements = [
        # Time,  Price Change, Volume Multiplier
        (0,      0.0,          1.0),     # 1000.00, normal volume
        (5,     +2.0,          1.1),     # 1002.00, slightly higher volume
        (10,    +1.0,          0.9),     # 1003.00, lower volume
        (15,    -5.0,          1.8),     # 998.00, high volume (signal opportunity)
        (20,    -2.0,          1.6),     # 996.00, high volume (stronger signal)
        (25,    +3.0,          1.2),     # 999.00, normal volume (reversion)
        (30,    +2.0,          1.0),     # 1001.00, normal volume (target reached)
        (35,    +1.0,          0.8),     # 1002.00, low volume
        (40,    -1.0,          0.9),     # 1001.00, low volume
        (45,     0.0,          1.1),     # 1001.00, normal volume
    ]

    base_volume = 10000

    for i, (minute_offset, price_change, volume_mult) in enumerate(price_movements):
        timestamp = base_time + timedelta(minutes=minute_offset)

        # Calculate OHLC around the close price
        close_price = base_price + Decimal(str(price_change))
        open_price = close_price - Decimal('0.5') if i > 0 else close_price
        high_price = close_price + Decimal('2.0')
        low_price = close_price - Decimal('1.5')

        volume = int(base_volume * volume_mult)

        market_data.append(MarketData(
            symbol="DEMO.NS",
            timestamp=timestamp,
            timeframe='5m',
            open=open_price,
            high=high_price,
            low=low_price,
            close=close_price,
            volume=volume
        ))

    return market_data


def demo_indicator_calculations():
    """Demonstrate indicator calculations."""
    print("\n" + "="*60)
    print("INDICATOR CALCULATIONS DEMO")
    print("="*60)

    # Create sample data
    market_data = create_sample_data()

    # Initialize indicator manager
    indicator_manager = IndicatorManager(volume_sma_period=5)

    print(f"\nProcessing {len(market_data)} market data points...")
    print("\nTime     | Price  | Volume | VWAP   | Vol SMA | Dev%   | Signal")
    print("-" * 70)

    for data in market_data:
        result = indicator_manager.process_data_point(
            timestamp=data.timestamp,
            high=float(data.high),
            low=float(data.low),
            close=float(data.close),
            volume=data.volume
        )

        time_str = data.timestamp.strftime("%H:%M")
        price = result['close']
        volume = result['volume']
        vwap = result.get('vwap', 0)
        vol_sma = result.get('volume_sma')
        deviation = result.get('price_deviation_pct', 0)

        signal_indicator = ""
        if result.get('is_below_vwap_threshold') and result.get('is_high_volume'):
            signal_indicator = " 🚀 ENTRY!"
        elif result.get('is_below_vwap_threshold'):
            signal_indicator = " ⚠️  Low Vol"
        elif result.get('is_high_volume'):
            signal_indicator = " 📈 High Vol"

        vol_sma_str = f"{vol_sma:.0f}" if vol_sma else "N/A"

        print(f"{time_str} | {price:6.2f} | {volume:6d} | {vwap:6.2f} | {vol_sma_str:>6s} | "
              f"{deviation:5.1f}% |{signal_indicator}")


def demo_strategy_execution():
    """Demonstrate complete strategy execution."""
    print("\n" + "="*60)
    print("STRATEGY EXECUTION DEMO")
    print("="*60)

    # Initialize strategy
    strategy = VWAPMeanReversionStrategy(volume_sma_period=5)

    # Create sample data
    market_data = create_sample_data()

    print(f"\nInitializing strategy with {len(market_data)} data points...")

    # Process data through strategy
    signals_generated = []

    for i, data in enumerate(market_data):
        print(f"\nCandle {i+1}: {data.timestamp.strftime('%H:%M')} - Price: {data.close}")

        result = strategy.process_market_data(data)

        # Display indicator status
        indicators = result['indicators']
        if indicators.get('indicators_ready'):
            print(f"  VWAP: {indicators['vwap']:.2f}")
            print(f"  Volume SMA: {indicators.get('volume_sma', 'N/A')}")
            print(f"  Price Deviation: {indicators['price_deviation_pct']:.1f}%")

            # Check for signals
            signal = result['signal']
            signal_type = signal.get('signal_type', 'NO_SIGNAL')

            if signal_type != 'NO_SIGNAL':
                confidence = signal.get('confidence', 0) * 100
                print(f"  🎯 SIGNAL: {signal_type} (Confidence: {confidence:.0f}%)")
                reasoning = signal.get('reasoning', [])
                for reason in reasoning:
                    print(f"    • {reason}")
                signals_generated.append((i+1, signal_type, confidence))
            else:
                print(f"  ⚪ No signal generated")
                reasoning = signal.get('reasoning', [])
                if reasoning:
                    print(f"    Reason: {reasoning[0]}")
        else:
            print(f"  ⏳ Indicators not ready yet...")

    # Summary
    print(f"\n📋 SUMMARY:")
    print(f"   Total candles processed: {len(market_data)}")
    print(f"   Signals generated: {len(signals_generated)}")

    if signals_generated:
        print(f"\n🎯 SIGNALS GENERATED:")
        for candle_num, signal_type, confidence in signals_generated:
            print(f"   Candle {candle_num}: {signal_type} ({confidence:.0f}% confidence)")


def demo_risk_integration():
    """Demonstrate risk management integration."""
    print("\n" + "="*60)
    print("RISK MANAGEMENT INTEGRATION DEMO")
    print("="*60)

    strategy = VWAPMeanReversionStrategy()

    # Test position opening with risk validation
    print("\n💼 Testing Position Opening...")

    # Test valid position
    print("\nTest 1: Valid position size")
    result = strategy.open_position(
        entry_price=1000.0,
        quantity=5,  # Small position
        stop_loss_price=995.0,
        target_price=1005.0
    )
    print(f"Result: {result['message']}")

    # Test oversized position
    print("\nTest 2: Oversized position")
    result = strategy.open_position(
        entry_price=1000.0,
        quantity=500,  # Large position
        stop_loss_price=995.0,
        target_price=1005.0
    )
    print(f"Result: {result['message']}")

    # Strategy status
    print(f"\n📊 Strategy Status:")
    status = strategy.get_strategy_status()
    print(f"   Active: {status['is_active']}")
    print(f"   Risk per trade: {status['configuration']['risk_per_trade']:.1%}")
    print(f"   Max daily loss: {status['configuration']['max_daily_loss']:.1%}")


def main():
    """Main demo function."""
    print("🚀 VWAP Mean Reversion Strategy Demo")
    print("="*60)
    print("This demo shows the complete strategy implementation:")
    print("• Indicator calculations (VWAP, Volume SMA)")
    print("• Signal generation (Entry/Exit logic)")
    print("• Risk management integration")
    print("• Time-based constraints")

    try:
        # Run demos
        demo_indicator_calculations()
        demo_strategy_execution()
        demo_risk_integration()

        print("\n" + "="*60)
        print("✅ DEMO COMPLETED SUCCESSFULLY!")
        print("="*60)
        print("\n🎯 Key Takeaways:")
        print("• VWAP calculation works with intraday reset")
        print("• Volume SMA identifies high-volume periods")
        print("• Strategy generates signals based on both conditions")
        print("• Risk management validates all position sizes")
        print("• Time constraints prevent late-day entries")

        print("\n📋 Next Steps:")
        print("• Sprint 3: Risk Manager implementation")
        print("• Sprint 4: Backtesting engine")
        print("• Sprint 5: Execution engine")
        print("• Sprint 6: Dashboard and monitoring")

        return 0

    except Exception as e:
        print(f"\n❌ Demo failed with error: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == '__main__':
    sys.exit(main())