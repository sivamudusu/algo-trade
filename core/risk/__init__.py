"""
Risk management system for comprehensive capital protection.

This module implements the MOST CRITICAL component of the trading system:
the RiskManager that ensures no trade can be executed without proper validation.

Components:
- RiskManager: Core risk control engine
- Position sizing validation
- Daily loss tracking and enforcement
- Trade count limits
- Kill switch mechanisms
"""

from .risk_manager import RiskManager

__all__ = ["RiskManager"]