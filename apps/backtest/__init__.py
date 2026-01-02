"""
Backtesting Engine for Algorithmic Trading Strategy Validation.

This module provides comprehensive backtesting capabilities for trading strategies,
including historical data simulation, order execution simulation, and performance analysis.

Key Components:
- BacktestEngine: Core execution loop for candle-by-candle simulation
- OrderExecutor: Realistic order fill simulation with costs
- StateManager: Portfolio and position state tracking
- CostCalculator: Slippage, brokerage, and tax calculations
- PerformanceAnalyzer: Comprehensive metrics and reporting

Design Principles:
- Risk-first: All risk rules enforced via existing RiskManager
- No look-ahead bias: Only use data up to current candle
- Realistic costs: Include slippage, brokerage, and taxes
- Comprehensive metrics: Detailed performance analysis
- Daily state management: Proper daily resets and tracking
"""

from .backtest_engine import BacktestEngine
from .order_executor import OrderExecutor
from .cost_calculator import CostCalculator
from .state_manager import BacktestStateManager
from .performance_analyzer import PerformanceAnalyzer

__all__ = [
    "BacktestEngine",
    "OrderExecutor",
    "CostCalculator",
    "BacktestStateManager",
    "PerformanceAnalyzer"
]