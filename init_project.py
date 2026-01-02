#!/usr/bin/env python3
"""
Project initialization script for Algo Trading MVP.

This script initializes the database, validates configuration,
and provides a quick health check of all foundation components.

Usage:
    python init_project.py          # Initialize with SQLite
    python init_project.py --reset  # Reset database (DANGEROUS!)
    python init_project.py --test   # Run basic health checks
"""

import argparse
import sys
from datetime import datetime, timedelta

from core.database import init_database, get_database_health, db_manager
from core.config import print_configuration, validate_configuration
from core.market_data import MarketDataService
from core.models.system import SystemHealth


def init_foundation():
    """Initialize the project foundation."""
    print("🚀 Initializing Algo Trading MVP Foundation...")
    print("="*60)

    # 1. Initialize database
    print("📊 1. Initializing Database...")
    try:
        init_database()
        db_health = get_database_health()
        if db_health['is_connected']:
            print(f"   ✅ Database connected: {db_health['database_type']}")
        else:
            print("   ❌ Database connection failed")
            return False
    except Exception as e:
        print(f"   ❌ Database initialization failed: {e}")
        return False

    # 2. Validate configuration
    print("\n⚙️  2. Validating Configuration...")
    try:
        validation = validate_configuration()
        if validation['valid']:
            print("   ✅ Configuration validation passed")
        else:
            print("   ⚠️  Configuration has issues:")
            for error in validation['invalid_configs']:
                print(f"      • {error}")
            for missing in validation['missing_configs']:
                print(f"      • Missing: {missing}")
    except Exception as e:
        print(f"   ❌ Configuration validation failed: {e}")

    # 3. Test market data service
    print("\n📈 3. Testing Market Data Service...")
    try:
        market_service = MarketDataService()
        # Test symbol validation
        is_valid = market_service.validate_symbol("RELIANCE.NS")
        if is_valid:
            print("   ✅ Market data service operational")
        else:
            print("   ⚠️  Market data service has limited functionality")
    except Exception as e:
        print(f"   ❌ Market data service test failed: {e}")

    # 4. Update system health
    print("\n🏥 4. Updating System Health...")
    try:
        with db_manager.get_session() as session:
            # Update component health
            components = [
                ('database_connection', 'HEALTHY', 'Database initialized successfully'),
                ('market_data_service', 'HEALTHY', 'Market data service ready'),
                ('risk_manager', 'DOWN', 'Not yet implemented'),
                ('strategy_engine', 'DOWN', 'Not yet implemented'),
                ('execution_engine', 'DOWN', 'Not yet implemented'),
                ('broker_api', 'DOWN', 'Not yet implemented')
            ]

            for component, status, message in components:
                health = session.query(SystemHealth).filter_by(component=component).first()
                if health:
                    health.status = status
                    health.message = message
                    health.last_check = datetime.now()
                else:
                    health = SystemHealth(
                        component=component,
                        status=status,
                        message=message,
                        last_check=datetime.now()
                    )
                    session.add(health)

            session.commit()
            print("   ✅ System health updated")
    except Exception as e:
        print(f"   ❌ System health update failed: {e}")

    print("\n" + "="*60)
    print("🎉 Foundation initialization completed!")
    return True


def run_health_checks():
    """Run comprehensive health checks."""
    print("🔍 Running Health Checks...")
    print("="*60)

    # Ensure database is initialized first
    try:
        init_database()
    except Exception as e:
        print(f"⚠️  Database initialization issue: {e}")

    checks_passed = 0
    total_checks = 6

    # 1. Database connectivity
    print("1. Database Connectivity...")
    try:
        db_health = get_database_health()
        if db_health['is_connected']:
            print("   ✅ Database connection healthy")
            checks_passed += 1
        else:
            print("   ❌ Database connection failed")
    except Exception as e:
        print(f"   ❌ Database check failed: {e}")

    # 2. Configuration validation
    print("\n2. Configuration Validation...")
    try:
        validation = validate_configuration()
        if validation['valid']:
            print("   ✅ Configuration is valid")
            checks_passed += 1
        else:
            print(f"   ⚠️  Configuration issues: {len(validation['invalid_configs'])} errors")
    except Exception as e:
        print(f"   ❌ Configuration check failed: {e}")

    # 3. Database schema integrity
    print("\n3. Database Schema Integrity...")
    try:
        with db_manager.get_session() as session:
            # Test basic queries on all main tables
            from core.models import (
                MarketData, Position, Order, Trade,
                DailyRiskSummary, SystemConfig, SystemHealth
            )

            table_counts = {
                'market_data': session.query(MarketData).count(),
                'positions': session.query(Position).count(),
                'orders': session.query(Order).count(),
                'trades': session.query(Trade).count(),
                'system_config': session.query(SystemConfig).count(),
                'system_health': session.query(SystemHealth).count()
            }

            print("   ✅ All database tables accessible")
            for table, count in table_counts.items():
                print(f"      • {table}: {count} records")
            checks_passed += 1
    except Exception as e:
        print(f"   ❌ Schema integrity check failed: {e}")

    # 4. Model validation
    print("\n4. Model Validation...")
    try:
        from core.models.trading import Position, PositionSide
        from decimal import Decimal

        # Test model creation (without saving)
        test_position = Position(
            symbol="TEST.NS",
            side=PositionSide.BUY.value,
            quantity=100,
            entry_price=Decimal("1000.00"),
            stop_loss_price=Decimal("995.00"),
            position_size_pct=Decimal("0.005"),
            max_loss_amount=Decimal("500.00"),
            opened_at=datetime.now()
        )

        if test_position.is_risk_compliant:
            print("   ✅ Model validation and risk checks working")
            checks_passed += 1
        else:
            print("   ❌ Model risk validation failed")
    except Exception as e:
        print(f"   ❌ Model validation failed: {e}")

    # 5. Market data service
    print("\n5. Market Data Service...")
    try:
        market_service = MarketDataService()
        stats = market_service.get_database_stats()
        print(f"   ✅ Market data service functional")
        print(f"      • Provider: {stats['provider']}")
        print(f"      • Records: {stats['total_records']}")
        print(f"      • Symbols: {stats['unique_symbols']}")
        checks_passed += 1
    except Exception as e:
        print(f"   ❌ Market data service check failed: {e}")

    # 6. Configuration system
    print("\n6. Configuration System...")
    try:
        from core.config import TradingConfig, RiskConfig

        trading_config = TradingConfig()
        risk_config = RiskConfig()

        # Test configuration access
        start_time = trading_config.trading_start_time
        risk_pct = risk_config.risk_per_trade_percentage

        print("   ✅ Configuration system operational")
        print(f"      • Trading start: {start_time}")
        print(f"      • Risk per trade: {risk_pct:.3f}%")
        checks_passed += 1
    except Exception as e:
        print(f"   ❌ Configuration system check failed: {e}")

    # Summary
    print("\n" + "="*60)
    print(f"📊 Health Check Results: {checks_passed}/{total_checks} passed")

    if checks_passed == total_checks:
        print("🎉 ALL HEALTH CHECKS PASSED - System ready for Sprint 2!")
    elif checks_passed >= 4:
        print("⚠️  Most checks passed - Minor issues need attention")
    else:
        print("❌ Multiple issues detected - Foundation needs fixes")

    return checks_passed == total_checks


def reset_database():
    """Reset the database (DANGEROUS!)."""
    print("⚠️  WARNING: Database Reset Requested")
    print("This will DELETE ALL DATA and recreate tables.")
    print("\nType 'RESET_DATABASE' to confirm:")

    confirmation = input().strip()
    if confirmation != 'RESET_DATABASE':
        print("❌ Reset cancelled.")
        return False

    try:
        db_manager.reset_database()
        print("✅ Database reset completed.")
        return True
    except Exception as e:
        print(f"❌ Database reset failed: {e}")
        return False


def main():
    """Main initialization script."""
    parser = argparse.ArgumentParser(description='Initialize Algo Trading MVP')
    parser.add_argument('--reset', action='store_true',
                      help='Reset database (DANGEROUS!)')
    parser.add_argument('--test', action='store_true',
                      help='Run health checks only')
    parser.add_argument('--config', action='store_true',
                      help='Show configuration')

    args = parser.parse_args()

    if args.reset:
        if reset_database():
            print("Database reset. Run without --reset to reinitialize.")
        sys.exit(0)

    if args.config:
        print_configuration()
        sys.exit(0)

    if args.test:
        success = run_health_checks()
        sys.exit(0 if success else 1)

    # Default: full initialization
    print("Algo Trading MVP - Foundation Initialization")
    print(f"Timestamp: {datetime.now().isoformat()}")
    print("")

    success = init_foundation()

    if success:
        print("\n🔍 Running post-initialization health checks...")
        run_health_checks()

        print("\n📋 Next Steps:")
        print("   1. Run tests: pytest tests/ -v")
        print("   2. Start Sprint 2: Strategy Engine development")
        print("   3. See PROJECT_PLAN.md for detailed roadmap")

    sys.exit(0 if success else 1)


if __name__ == '__main__':
    main()