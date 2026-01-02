"""
Paper Trading Application - Complete Paper Trading Implementation.

This module provides a complete paper trading application that integrates
the execution engine, broker simulation, and strategy execution for
realistic trading simulation.

Components:
- PaperTradingEngine: Main paper trading orchestrator
- PaperTradingSession: Trading session management
- RealTimePortfolioTracker: Real-time portfolio monitoring
- PaperTradingCallbacks: Event handling and notifications

Design Principles:
- Real-time simulation: Process market data as it arrives
- Identical to live trading: Same logic as live trading engine
- Comprehensive tracking: Track all aspects of trading performance
- Event-driven: Respond to market data and trading events
"""

from .paper_trading_engine import PaperTradingEngine
from .paper_trading_session import PaperTradingSession
from .realtime_portfolio_tracker import RealTimePortfolioTracker
from .callbacks import PaperTradingCallbacks

__all__ = [
    'PaperTradingEngine',
    'PaperTradingSession',
    'RealTimePortfolioTracker',
    'PaperTradingCallbacks'
]