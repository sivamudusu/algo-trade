"""
Broker API Abstraction Layer.

This module provides a unified interface for different broker implementations,
supporting both paper trading simulation and real broker integrations.

Components:
- BaseBroker: Abstract base class defining the broker interface
- PaperBroker: Paper trading simulation broker
- BrokerFactory: Factory for creating broker instances
- BrokerConfig: Configuration for broker connections

Design Principles:
- Unified interface: All brokers implement the same methods
- Error handling: Consistent error responses across implementations
- Real-time capabilities: Support for order status monitoring
- Paper trading: Full simulation for testing strategies
"""

from .base_broker import BaseBroker, BrokerError, OrderExecutionResult
from .paper_broker import PaperBroker
from .broker_factory import BrokerFactory, BrokerType
from .broker_config import BrokerConfig

__all__ = [
    'BaseBroker',
    'BrokerError',
    'OrderExecutionResult',
    'PaperBroker',
    'BrokerFactory',
    'BrokerType',
    'BrokerConfig'
]