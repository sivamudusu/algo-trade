#!/usr/bin/env python3
"""
Clear Risk Tables Script

This script clears only the daily_risk_summary and risk_events tables
while preserving all other data (market data, etc.)
"""

import sys
import os

# Add project root to path
sys.path.append(os.getcwd())

from core.database import db_manager, init_database
from core.models.risk_management import DailyRiskSummary, RiskEvent

def clear_risk_tables():
    """Clear daily_risk_summary and risk_events tables."""
    print("🧹 CLEARING RISK TABLES")
    print("=" * 80)
    
    # Initialize database
    init_database()
    
    with db_manager.get_session() as session:
        try:
            # Count records before deletion
            risk_summary_count = session.query(DailyRiskSummary).count()
            risk_events_count = session.query(RiskEvent).count()
            
            print(f"📊 Found {risk_summary_count} records in daily_risk_summary")
            print(f"📊 Found {risk_events_count} records in risk_events")
            
            # Delete all records from daily_risk_summary
            deleted_summaries = session.query(DailyRiskSummary).delete()
            print(f"✅ Deleted {deleted_summaries} records from daily_risk_summary")
            
            # Delete all records from risk_events
            deleted_events = session.query(RiskEvent).delete()
            print(f"✅ Deleted {deleted_events} records from risk_events")
            
            # Commit the changes
            session.commit()
            
            print("\n" + "=" * 80)
            print("✅ RISK TABLES CLEARED SUCCESSFULLY")
            print("=" * 80)
            print("ℹ️  All other tables (market_data_cache, etc.) remain intact")
            
        except Exception as e:
            session.rollback()
            print(f"\n❌ ERROR: {e}")
            import traceback
            traceback.print_exc()
            sys.exit(1)
    
    # Dispose connection pool
    db_manager.dispose()

if __name__ == "__main__":
    clear_risk_tables()
