
import sys
import os

# Add project root to path
sys.path.append(os.getcwd())

from core.database import db_manager

def main():
    print("🧹 Resetting database...")
    try:
        db_manager.initialize()
        db_manager.drop_tables()
        db_manager.create_tables()
        db_manager.initialize_default_data()
        print("✅ Database reset complete.")
    except Exception as e:
        print(f"❌ Error resetting database: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
