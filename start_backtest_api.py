#!/usr/bin/env python3
"""
Backtesting API Server Launcher.

Starts the FastAPI server for backtesting functionality.
"""

import uvicorn
import logging
import sys
import os
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

# Add the project root to Python path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core.database import init_database

def main():
    """Start the Backtesting API server."""

    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )

    logger = logging.getLogger(__name__)

    try:
        # Initialize database
        logger.info("Initializing database...")
        init_database()
        logger.info("Database initialized successfully")

        # Start the server
        logger.info("Starting Backtesting API server...")
        logger.info("API Documentation: http://localhost:8001/api/docs")
        logger.info("Backtesting Dashboard: http://localhost:3000 (if Next.js is running)")

        uvicorn.run(
            "apps.backtest.main:app",
            host="0.0.0.0",
            port=8001,
            reload=True,
            log_level="info",
            access_log=True
        )

    except KeyboardInterrupt:
        logger.info("Server shutdown requested by user")
    except Exception as e:
        logger.error(f"Failed to start server: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()