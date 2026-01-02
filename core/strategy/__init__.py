"""
VWAP Mean Reversion strategy implementation.

This module contains the core strategy logic for the algorithmic trading MVP:
- VWAP Mean Reversion strategy implementation
- Signal generation and validation
- Entry/exit rule evaluation
- Time window constraints
- Risk-aware position management
"""

from .vwap_mean_reversion import VWAPMeanReversionStrategy
from .signal_generator import SignalGenerator

__all__ = [
    "VWAPMeanReversionStrategy",
    "SignalGenerator",
]