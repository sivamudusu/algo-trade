"""
Database connection and session management.

Provides:
- Database engine creation with proper configuration
- Session management with context managers
- Connection health checking
- Migration utilities
"""

import os
from contextlib import contextmanager
from typing import Generator, Optional
from urllib.parse import urlparse

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from .models.base import Base


class DatabaseManager:
    """
    Centralized database management for the trading system.

    Handles connection creation, session management, and health monitoring.
    Designed for both SQLite (development) and PostgreSQL (production).
    """

    def __init__(self, database_url: Optional[str] = None):
        """
        Initialize database manager.

        Args:
            database_url: Database connection string. If None, reads from environment.
        """
        self.database_url = database_url or os.getenv(
            "DATABASE_URL", "sqlite:///./data/algo_trade.db"
        )
        self.engine: Optional[Engine] = None
        self.session_factory: Optional[sessionmaker] = None
        self._is_sqlite = self.database_url.startswith("sqlite")

    def initialize(self) -> None:
        """Initialize database connection and session factory."""
        if self.engine is not None:
            return  # Already initialized

        # Create engine with appropriate configuration
        if self._is_sqlite:
            self.engine = create_engine(
                self.database_url,
                echo=False,  # Set to True for SQL debugging
                pool_pre_ping=True,
                connect_args={"check_same_thread": False},
            )
            # Enable SQLite foreign key constraints
            event.listen(self.engine, "connect", self._set_sqlite_pragma)
        else:
            # PostgreSQL configuration
            self.engine = create_engine(
                self.database_url,
                echo=False,
                pool_pre_ping=True,
                pool_size=10,
                max_overflow=20,
                pool_recycle=3600,
            )

        # Create session factory
        self.session_factory = sessionmaker(
            bind=self.engine,
            autocommit=False,
            autoflush=False,
        )

    def _set_sqlite_pragma(self, dbapi_connection, connection_record):
        """Set SQLite pragmas for better performance and integrity."""
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA synchronous=NORMAL")
        cursor.execute("PRAGMA temp_store=MEMORY")
        cursor.close()

    def create_tables(self) -> None:
        """Create all database tables."""
        if self.engine is None:
            raise RuntimeError("Database not initialized. Call initialize() first.")

        # Import all models to ensure they're registered
        from .models import (
            DailyRiskSummary,
            Indicators,
            MarketData,
            Order,
            Position,
            RiskEvent,
            SystemConfig,
            SystemHealth,
            Trade,
        )

        Base.metadata.create_all(bind=self.engine)

    def drop_tables(self) -> None:
        """Drop all database tables. USE WITH CAUTION!"""
        if self.engine is None:
            raise RuntimeError("Database not initialized. Call initialize() first.")

        Base.metadata.drop_all(bind=self.engine)

    @contextmanager
    def get_session(self) -> Generator[Session, None, None]:
        """
        Get a database session with automatic cleanup.

        Usage:
            with db_manager.get_session() as session:
                # Use session here
                session.query(Position).all()
        """
        if self.session_factory is None:
            raise RuntimeError("Database not initialized. Call initialize() first.")

        session = self.session_factory()
        try:
            yield session
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def get_session_sync(self) -> Session:
        """
        Get a database session for synchronous use.

        Note: Remember to close the session manually!
        """
        if self.session_factory is None:
            raise RuntimeError("Database not initialized. Call initialize() first.")

        return self.session_factory()

    def check_connection(self) -> bool:
        """
        Check if database connection is healthy.

        Returns:
            bool: True if connection is working
        """
        try:
            if self.engine is None:
                return False

            with self.engine.connect() as connection:
                connection.execute(text("SELECT 1"))
                return True
        except Exception:
            return False

    def get_database_info(self) -> dict:
        """
        Get database information for monitoring.

        Returns:
            dict: Database connection details and health
        """
        parsed_url = urlparse(self.database_url)

        return {
            "database_type": parsed_url.scheme,
            "host": parsed_url.hostname or "local",
            "database": parsed_url.path.lstrip("/") if parsed_url.path else "unknown",
            "is_connected": self.check_connection(),
            "engine_initialized": self.engine is not None,
            "session_factory_ready": self.session_factory is not None,
        }

    def initialize_default_data(self) -> None:
        """Initialize database with default configuration and health records."""
        from datetime import datetime
        from .models.system import SystemConfig, SystemHealth

        with self.get_session() as session:
            # Check if default configs already exist
            existing_configs = session.query(SystemConfig).count()
            if existing_configs == 0:
                # Insert default system configuration
                for config_data in SystemConfig.get_default_configs():
                    config = SystemConfig(**config_data)
                    session.add(config)

            # Check if default health components exist
            existing_health = session.query(SystemHealth).count()
            if existing_health == 0:
                # Insert default system health components
                for health_data in SystemHealth.get_default_components():
                    health = SystemHealth(
                        component=health_data["component"],
                        status=health_data["status"],
                        message=health_data["message"],
                        last_check=datetime.now(),
                    )
                    session.add(health)

            session.commit()

    def reset_database(self) -> None:
        """
        Reset database by dropping and recreating all tables.

        USE WITH EXTREME CAUTION - THIS DELETES ALL DATA!
        """
        print("⚠️  WARNING: Resetting database - ALL DATA WILL BE LOST!")
        print("This operation will:")
        print("1. Drop all existing tables")
        print("2. Create fresh tables")
        print("3. Insert default configuration")

        confirm = input("Type 'RESET' to confirm: ")
        if confirm != "RESET":
            print("❌ Database reset cancelled")
            return

        try:
            self.drop_tables()
            self.create_tables()
            self.initialize_default_data()
            print("✅ Database reset completed successfully")
        except Exception as e:
            print(f"❌ Database reset failed: {e}")
            raise

    def cleanup(self) -> None:
        """
        Cleanup database connections and dispose of connection pool.

        This method should be called when shutting down the application
        to ensure all database connections are properly closed.
        """
        try:
            if hasattr(self, 'engine') and self.engine:
                # Dispose of the connection pool
                self.engine.dispose()
                print("Database connection pool disposed")
        except Exception as e:
            print(f"Error during database cleanup: {e}")


# Global database manager instance
db_manager = DatabaseManager()

# Register cleanup handler to ensure proper shutdown
import atexit
atexit.register(db_manager.cleanup)


def get_db_session() -> Generator[Session, None, None]:
    """
    Dependency injection helper for FastAPI.

    Usage:
        @app.get("/positions")
        def get_positions(db: Session = Depends(get_db_session)):
            return db.query(Position).all()
    """
    with db_manager.get_session() as session:
        yield session


# Convenience functions for common operations
def init_database(database_url: Optional[str] = None) -> None:
    """Initialize database with tables and default data."""
    global db_manager
    if database_url:
        db_manager = DatabaseManager(database_url)

    db_manager.initialize()
    db_manager.create_tables()
    db_manager.initialize_default_data()


def get_database_health() -> dict:
    """Get current database health status."""
    return db_manager.get_database_info()


if __name__ == "__main__":
    """Run database setup when script is executed directly."""
    import sys
    from datetime import datetime

    if len(sys.argv) > 1 and sys.argv[1] == "reset":
        # Reset database
        init_database()
        db_manager.reset_database()
    else:
        # Normal initialization
        print("Initializing database...")
        init_database()
        print("✅ Database initialized successfully")

        # Print connection info
        info = get_database_health()
        print(f"Database Type: {info['database_type']}")
        print(f"Database: {info['database']}")
        print(f"Connected: {info['is_connected']}")