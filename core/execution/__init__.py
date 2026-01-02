"""
Execution Engine Module - Real-time Order Execution and Portfolio Management.

This module provides the core execution engine for both paper trading and live trading:
- Order lifecycle management
- Real-time portfolio state tracking
- Integration with risk manager and strategy engine
- Broker API abstraction layer

Components:
- ExecutionEngine: Main orchestrator for order execution
- OrderManager: Order lifecycle and state tracking
- PortfolioManager: Real-time portfolio state management
- ExecutionState: Comprehensive state management during trading

Design Principles:
- Risk-first: All orders must pass risk validation before execution
- State persistence: All order and position data saved to database
- Error resilience: Graceful handling of broker disconnections and failures
- Integration: Seamless integration with existing strategy and risk systems
"""

from .execution_engine import ExecutionEngine
from .order_manager import OrderManager
from .portfolio_manager import PortfolioManager
from .execution_state import ExecutionState

__all__ = [
    'ExecutionEngine',
    'OrderManager',
    'PortfolioManager',
    'ExecutionState'
]