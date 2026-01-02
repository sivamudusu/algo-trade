#!/usr/bin/env python3
"""
Unified API Server Launcher.

Starts both Paper Trading and Backtesting API servers concurrently.
"""

import subprocess
import sys
import os
import time
import signal
import logging
from multiprocessing import Process

def start_paper_api():
    """Start Paper Trading API server."""
    os.execv(sys.executable, [sys.executable, "start_paper_api.py"])

def start_backtest_api():
    """Start Backtesting API server."""
    os.execv(sys.executable, [sys.executable, "start_backtest_api.py"])

def main():
    """Start both API servers."""

    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )

    logger = logging.getLogger(__name__)

    try:
        logger.info("Starting Algo Trading API servers...")
        logger.info("Paper Trading API: http://localhost:8000")
        logger.info("Backtesting API: http://localhost:8001")
        logger.info("API Documentation:")
        logger.info("  - Paper Trading: http://localhost:8000/api/docs")
        logger.info("  - Backtesting: http://localhost:8001/api/docs")
        logger.info("")
        logger.info("Connect your dashboard to these endpoints")
        logger.info("Press Ctrl+C to stop all servers")
        logger.info("")

        # Start servers in separate processes
        paper_process = Process(target=start_paper_api)
        backtest_process = Process(target=start_backtest_api)

        paper_process.start()
        time.sleep(2)  # Stagger startup
        backtest_process.start()

        # Wait for processes
        try:
            paper_process.join()
            backtest_process.join()
        except KeyboardInterrupt:
            logger.info("Shutdown requested by user")

    except Exception as e:
        logger.error(f"Error starting servers: {e}")
    finally:
        # Cleanup processes
        try:
            if 'paper_process' in locals() and paper_process.is_alive():
                paper_process.terminate()
                paper_process.join(timeout=5)
            if 'backtest_process' in locals() and backtest_process.is_alive():
                backtest_process.terminate()
                backtest_process.join(timeout=5)
        except Exception as e:
            logger.error(f"Error during cleanup: {e}")

        logger.info("All servers stopped")

if __name__ == "__main__":
    main()