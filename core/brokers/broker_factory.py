"""
Broker Factory - Factory Pattern for Creating Broker Instances.

This module provides a factory for creating different types of broker
implementations with proper configuration and initialization.

Key Features:
- Factory pattern for broker creation
- Configuration validation
- Broker type enumeration
- Error handling for unsupported brokers
- Easy extensibility for new broker types

Design Principles:
- Single responsibility: Only create brokers
- Open/closed: Easy to add new broker types
- Configuration driven: Use config to determine broker type
- Error safety: Handle configuration errors gracefully
"""

import logging
from enum import Enum
from typing import Dict, Any, Type, Optional

from .base_broker import BaseBroker, BrokerError
from .paper_broker import PaperBroker
from .broker_config import BrokerConfig

logger = logging.getLogger(__name__)


class BrokerType(Enum):
    """Supported broker types."""
    PAPER = "paper"
    # Future broker types can be added here
    # ZERODHA = "zerodha"
    # UPSTOX = "upstox"
    # INTERACTIVE_BROKERS = "interactive_brokers"


class BrokerFactory:
    """
    Factory class for creating broker instances.

    Provides a centralized way to create and configure different
    types of brokers based on configuration.
    """

    # Registry of available broker implementations
    _broker_registry: Dict[BrokerType, Type[BaseBroker]] = {
        BrokerType.PAPER: PaperBroker,
    }

    @classmethod
    def create_broker(cls, broker_type: BrokerType, config: Dict[str, Any]) -> BaseBroker:
        """
        Create a broker instance of the specified type.

        Args:
            broker_type: Type of broker to create
            config: Broker configuration

        Returns:
            BaseBroker: Configured broker instance

        Raises:
            BrokerError: If broker type not supported or configuration invalid
        """
        try:
            logger.info(f"Creating broker of type: {broker_type.value}")

            # Validate broker type
            if broker_type not in cls._broker_registry:
                raise BrokerError(
                    f"Unsupported broker type: {broker_type.value}",
                    error_code="UNSUPPORTED_BROKER",
                    details={'available_types': list(cls._broker_registry.keys())}
                )

            # Get broker class
            broker_class = cls._broker_registry[broker_type]

            # Validate configuration
            cls._validate_broker_config(broker_type, config)

            # Create and return broker instance
            broker = broker_class(config)

            logger.info(f"Broker created successfully: {broker_type.value}")
            return broker

        except BrokerError:
            raise
        except Exception as e:
            logger.error(f"Failed to create broker: {e}")
            raise BrokerError(
                f"Broker creation failed: {str(e)}",
                error_code="CREATION_FAILED",
                details={'broker_type': broker_type.value}
            )

    @classmethod
    def create_broker_from_config(cls, config: BrokerConfig) -> BaseBroker:
        """
        Create broker from BrokerConfig object.

        Args:
            config: BrokerConfig instance

        Returns:
            BaseBroker: Configured broker instance
        """
        broker_type = BrokerType(config.broker_type)
        return cls.create_broker(broker_type, config.to_dict())

    @classmethod
    def create_paper_broker(cls, initial_capital: float = 100000, **kwargs) -> BaseBroker:
        """
        Convenience method to create a paper broker.

        Args:
            initial_capital: Starting capital for paper trading
            **kwargs: Additional configuration options

        Returns:
            BaseBroker: Configured paper broker
        """
        config = {
            'initial_capital': initial_capital,
            'commission_per_order': kwargs.get('commission_per_order', 20),
            'slippage_buy_pct': kwargs.get('slippage_buy_pct', 0.0005),
            'slippage_sell_pct': kwargs.get('slippage_sell_pct', 0.0005),
            'partial_fill_enabled': kwargs.get('partial_fill_enabled', False),
            'order_delay_ms': kwargs.get('order_delay_ms', 0),
            **kwargs
        }

        return cls.create_broker(BrokerType.PAPER, config)

    @classmethod
    def get_supported_broker_types(cls) -> list[str]:
        """
        Get list of supported broker types.

        Returns:
            list[str]: List of supported broker type names
        """
        return [broker_type.value for broker_type in cls._broker_registry.keys()]

    @classmethod
    def register_broker_type(
        cls,
        broker_type: BrokerType,
        broker_class: Type[BaseBroker]
    ) -> None:
        """
        Register a new broker type (for extensibility).

        Args:
            broker_type: Broker type enum
            broker_class: Broker implementation class
        """
        if not issubclass(broker_class, BaseBroker):
            raise ValueError(f"Broker class must inherit from BaseBroker")

        cls._broker_registry[broker_type] = broker_class
        logger.info(f"Registered new broker type: {broker_type.value}")

    @classmethod
    def _validate_broker_config(cls, broker_type: BrokerType, config: Dict[str, Any]) -> None:
        """
        Validate broker configuration.

        Args:
            broker_type: Type of broker
            config: Configuration to validate

        Raises:
            BrokerError: If configuration is invalid
        """
        if broker_type == BrokerType.PAPER:
            cls._validate_paper_broker_config(config)
        else:
            # For future broker types, add validation here
            pass

    @classmethod
    def _validate_paper_broker_config(cls, config: Dict[str, Any]) -> None:
        """
        Validate paper broker configuration.

        Args:
            config: Paper broker configuration

        Raises:
            BrokerError: If configuration is invalid
        """
        required_fields = []  # Paper broker has all optional fields with defaults
        optional_fields = {
            'initial_capital': (int, float),
            'commission_per_order': (int, float),
            'slippage_buy_pct': (int, float),
            'slippage_sell_pct': (int, float),
            'partial_fill_enabled': bool,
            'order_delay_ms': (int, float)
        }

        # Check required fields
        for field in required_fields:
            if field not in config:
                raise BrokerError(
                    f"Missing required configuration field: {field}",
                    error_code="INVALID_CONFIG",
                    details={'missing_field': field}
                )

        # Validate field types and ranges
        for field, value in config.items():
            if field in optional_fields:
                expected_types = optional_fields[field]
                if not isinstance(value, expected_types):
                    raise BrokerError(
                        f"Invalid type for {field}: expected {expected_types}, got {type(value)}",
                        error_code="INVALID_CONFIG",
                        details={'field': field, 'value': value}
                    )

                # Range validation
                if field == 'initial_capital' and value <= 0:
                    raise BrokerError(
                        "Initial capital must be positive",
                        error_code="INVALID_CONFIG",
                        details={'field': field, 'value': value}
                    )

                if field in ['slippage_buy_pct', 'slippage_sell_pct'] and (value < 0 or value > 1):
                    raise BrokerError(
                        f"Slippage percentage must be between 0 and 1",
                        error_code="INVALID_CONFIG",
                        details={'field': field, 'value': value}
                    )

                if field == 'order_delay_ms' and value < 0:
                    raise BrokerError(
                        "Order delay cannot be negative",
                        error_code="INVALID_CONFIG",
                        details={'field': field, 'value': value}
                    )

    @classmethod
    def create_test_brokers(cls) -> Dict[str, BaseBroker]:
        """
        Create test brokers for different scenarios.

        Returns:
            Dict[str, BaseBroker]: Dictionary of test brokers
        """
        test_brokers = {}

        # Standard paper broker
        test_brokers['standard'] = cls.create_paper_broker(
            initial_capital=100000,
            commission_per_order=20,
            slippage_buy_pct=0.0005,
            slippage_sell_pct=0.0005
        )

        # High-capital paper broker
        test_brokers['high_capital'] = cls.create_paper_broker(
            initial_capital=1000000,
            commission_per_order=10,
            slippage_buy_pct=0.0002,
            slippage_sell_pct=0.0002
        )

        # High-cost paper broker (for testing cost impact)
        test_brokers['high_cost'] = cls.create_paper_broker(
            initial_capital=100000,
            commission_per_order=100,
            slippage_buy_pct=0.002,
            slippage_sell_pct=0.002
        )

        # Low-capital paper broker
        test_brokers['low_capital'] = cls.create_paper_broker(
            initial_capital=10000,
            commission_per_order=20,
            slippage_buy_pct=0.001,
            slippage_sell_pct=0.001
        )

        logger.info(f"Created {len(test_brokers)} test brokers")
        return test_brokers

    @classmethod
    def get_broker_info(cls, broker_type: BrokerType) -> Dict[str, Any]:
        """
        Get information about a broker type.

        Args:
            broker_type: Broker type to get info for

        Returns:
            Dict: Broker type information
        """
        if broker_type not in cls._broker_registry:
            raise BrokerError(f"Unknown broker type: {broker_type.value}")

        broker_class = cls._broker_registry[broker_type]

        return {
            'broker_type': broker_type.value,
            'class_name': broker_class.__name__,
            'module': broker_class.__module__,
            'supported': True,
            'description': broker_class.__doc__.split('\n')[0] if broker_class.__doc__ else "No description"
        }

    @classmethod
    def validate_broker_compatibility(cls, broker_type: BrokerType) -> Dict[str, Any]:
        """
        Validate if a broker type is compatible with the current system.

        Args:
            broker_type: Broker type to validate

        Returns:
            Dict: Compatibility validation results
        """
        validation_results = {
            'compatible': True,
            'issues': [],
            'broker_type': broker_type.value
        }

        try:
            # Check if broker type is registered
            if broker_type not in cls._broker_registry:
                validation_results['compatible'] = False
                validation_results['issues'].append(f"Broker type not registered: {broker_type.value}")
                return validation_results

            # For paper broker, always compatible
            if broker_type == BrokerType.PAPER:
                return validation_results

            # For future broker types, add specific compatibility checks here
            # e.g., check for required dependencies, API keys, etc.

        except Exception as e:
            validation_results['compatible'] = False
            validation_results['issues'].append(f"Validation error: {str(e)}")

        return validation_results