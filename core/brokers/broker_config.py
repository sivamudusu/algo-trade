"""
Broker Configuration - Configuration Management for Broker Connections.

This module provides configuration classes and utilities for managing
broker connection settings and trading parameters.

Key Features:
- Type-safe configuration classes
- Environment variable support
- Configuration validation
- Default value management
- Serialization/deserialization

Design Principles:
- Type safety: Use dataclasses and type hints
- Environment aware: Support config from environment variables
- Validation: Validate configuration values
- Extensibility: Easy to add new configuration options
"""

import os
import logging
from dataclasses import dataclass, field
from typing import Dict, Any, Optional, Union
from decimal import Decimal
from pathlib import Path
import json

logger = logging.getLogger(__name__)


@dataclass
class BrokerConfig:
    """
    Base broker configuration class.

    Provides common configuration options that apply to all broker types.
    """

    broker_type: str = "paper"
    broker_name: Optional[str] = None
    environment: str = "development"  # development, staging, production

    # Connection settings
    connection_timeout: int = 30  # seconds
    request_timeout: int = 10  # seconds
    max_retries: int = 3
    retry_delay: float = 1.0  # seconds

    # Order settings
    order_timeout: int = 300  # seconds
    max_order_size: Optional[int] = None
    min_order_size: int = 1

    # Risk settings
    position_size_limit: Optional[Decimal] = None
    daily_loss_limit: Optional[Decimal] = None

    # Logging and monitoring
    enable_logging: bool = True
    log_level: str = "INFO"
    enable_order_logging: bool = True

    def to_dict(self) -> Dict[str, Any]:
        """Convert configuration to dictionary."""
        data = {}
        for key, value in self.__dict__.items():
            if isinstance(value, Decimal):
                data[key] = float(value)
            elif isinstance(value, Path):
                data[key] = str(value)
            else:
                data[key] = value
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'BrokerConfig':
        """Create configuration from dictionary."""
        # Convert relevant string values back to appropriate types
        if 'position_size_limit' in data and data['position_size_limit'] is not None:
            data['position_size_limit'] = Decimal(str(data['position_size_limit']))
        if 'daily_loss_limit' in data and data['daily_loss_limit'] is not None:
            data['daily_loss_limit'] = Decimal(str(data['daily_loss_limit']))

        return cls(**data)

    def validate(self) -> tuple[bool, list[str]]:
        """
        Validate configuration values.

        Returns:
            tuple[bool, list[str]]: (is_valid, error_messages)
        """
        errors = []

        # Validate timeouts
        if self.connection_timeout <= 0:
            errors.append("Connection timeout must be positive")

        if self.request_timeout <= 0:
            errors.append("Request timeout must be positive")

        if self.order_timeout <= 0:
            errors.append("Order timeout must be positive")

        # Validate retry settings
        if self.max_retries < 0:
            errors.append("Max retries cannot be negative")

        if self.retry_delay < 0:
            errors.append("Retry delay cannot be negative")

        # Validate order sizes
        if self.min_order_size <= 0:
            errors.append("Minimum order size must be positive")

        if self.max_order_size is not None and self.max_order_size <= self.min_order_size:
            errors.append("Maximum order size must be greater than minimum order size")

        # Validate risk limits
        if self.position_size_limit is not None and self.position_size_limit <= 0:
            errors.append("Position size limit must be positive")

        if self.daily_loss_limit is not None and self.daily_loss_limit <= 0:
            errors.append("Daily loss limit must be positive")

        # Validate environment
        valid_environments = ["development", "staging", "production"]
        if self.environment not in valid_environments:
            errors.append(f"Environment must be one of: {valid_environments}")

        # Validate log level
        valid_log_levels = ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
        if self.log_level not in valid_log_levels:
            errors.append(f"Log level must be one of: {valid_log_levels}")

        return len(errors) == 0, errors


@dataclass
class PaperBrokerConfig(BrokerConfig):
    """
    Configuration for paper trading broker.

    Extends base configuration with paper trading specific options.
    """

    broker_type: str = "paper"

    # Paper trading settings
    initial_capital: Decimal = field(default_factory=lambda: Decimal('100000'))
    commission_per_order: Decimal = field(default_factory=lambda: Decimal('20'))
    commission_percentage: Decimal = field(default_factory=lambda: Decimal('0'))

    # Slippage modeling
    slippage_buy_pct: Decimal = field(default_factory=lambda: Decimal('0.0005'))  # 0.05%
    slippage_sell_pct: Decimal = field(default_factory=lambda: Decimal('0.0005'))  # 0.05%
    variable_slippage: bool = False  # Vary slippage based on market conditions

    # Order execution simulation
    partial_fill_enabled: bool = False
    partial_fill_probability: float = 0.1  # 10% chance of partial fill
    order_delay_ms: int = 0  # Simulated order delay
    rejection_probability: float = 0.0  # 0% chance of order rejection

    # Market simulation
    use_real_market_data: bool = True
    simulate_market_hours: bool = True
    weekend_trading: bool = False

    # Portfolio simulation
    enable_margin: bool = False
    margin_ratio: Decimal = field(default_factory=lambda: Decimal('1.0'))
    interest_rate: Decimal = field(default_factory=lambda: Decimal('0.05'))  # 5% annual

    def validate(self) -> tuple[bool, list[str]]:
        """Validate paper broker configuration."""
        is_valid, errors = super().validate()

        # Validate paper-specific settings
        if self.initial_capital <= 0:
            errors.append("Initial capital must be positive")

        if self.commission_per_order < 0:
            errors.append("Commission per order cannot be negative")

        if self.commission_percentage < 0 or self.commission_percentage > 1:
            errors.append("Commission percentage must be between 0 and 1")

        if self.slippage_buy_pct < 0 or self.slippage_buy_pct > 1:
            errors.append("Buy slippage percentage must be between 0 and 1")

        if self.slippage_sell_pct < 0 or self.slippage_sell_pct > 1:
            errors.append("Sell slippage percentage must be between 0 and 1")

        if self.partial_fill_probability < 0 or self.partial_fill_probability > 1:
            errors.append("Partial fill probability must be between 0 and 1")

        if self.rejection_probability < 0 or self.rejection_probability > 1:
            errors.append("Rejection probability must be between 0 and 1")

        if self.order_delay_ms < 0:
            errors.append("Order delay cannot be negative")

        if self.margin_ratio <= 0:
            errors.append("Margin ratio must be positive")

        if self.interest_rate < 0:
            errors.append("Interest rate cannot be negative")

        return len(errors) == 0, errors


class ConfigManager:
    """
    Configuration manager for broker settings.

    Provides utilities for loading, saving, and managing broker configurations.
    """

    @staticmethod
    def load_from_file(file_path: Union[str, Path]) -> BrokerConfig:
        """
        Load configuration from JSON file.

        Args:
            file_path: Path to configuration file

        Returns:
            BrokerConfig: Loaded configuration

        Raises:
            FileNotFoundError: If file doesn't exist
            ValueError: If file format is invalid
        """
        file_path = Path(file_path)

        if not file_path.exists():
            raise FileNotFoundError(f"Configuration file not found: {file_path}")

        try:
            with open(file_path, 'r') as f:
                data = json.load(f)

            broker_type = data.get('broker_type', 'paper')

            if broker_type == 'paper':
                return PaperBrokerConfig.from_dict(data)
            else:
                return BrokerConfig.from_dict(data)

        except json.JSONDecodeError as e:
            raise ValueError(f"Invalid JSON in configuration file: {e}")
        except Exception as e:
            raise ValueError(f"Error loading configuration: {e}")

    @staticmethod
    def save_to_file(config: BrokerConfig, file_path: Union[str, Path]) -> None:
        """
        Save configuration to JSON file.

        Args:
            config: Configuration to save
            file_path: Path to save configuration
        """
        file_path = Path(file_path)
        file_path.parent.mkdir(parents=True, exist_ok=True)

        try:
            with open(file_path, 'w') as f:
                json.dump(config.to_dict(), f, indent=2, default=str)

            logger.info(f"Configuration saved to: {file_path}")

        except Exception as e:
            logger.error(f"Failed to save configuration: {e}")
            raise

    @staticmethod
    def load_from_environment(prefix: str = "BROKER_") -> Dict[str, Any]:
        """
        Load configuration from environment variables.

        Args:
            prefix: Environment variable prefix

        Returns:
            Dict: Configuration data from environment
        """
        config_data = {}

        # Map environment variables to config keys
        env_mappings = {
            f"{prefix}TYPE": "broker_type",
            f"{prefix}NAME": "broker_name",
            f"{prefix}ENVIRONMENT": "environment",
            f"{prefix}CONNECTION_TIMEOUT": ("connection_timeout", int),
            f"{prefix}REQUEST_TIMEOUT": ("request_timeout", int),
            f"{prefix}MAX_RETRIES": ("max_retries", int),
            f"{prefix}RETRY_DELAY": ("retry_delay", float),
            f"{prefix}ORDER_TIMEOUT": ("order_timeout", int),
            f"{prefix}INITIAL_CAPITAL": ("initial_capital", Decimal),
            f"{prefix}COMMISSION_PER_ORDER": ("commission_per_order", Decimal),
            f"{prefix}SLIPPAGE_BUY_PCT": ("slippage_buy_pct", Decimal),
            f"{prefix}SLIPPAGE_SELL_PCT": ("slippage_sell_pct", Decimal),
            f"{prefix}ENABLE_LOGGING": ("enable_logging", bool),
            f"{prefix}LOG_LEVEL": "log_level"
        }

        for env_var, mapping in env_mappings.items():
            env_value = os.environ.get(env_var)
            if env_value is not None:
                if isinstance(mapping, tuple):
                    config_key, value_type = mapping
                    try:
                        if value_type == bool:
                            config_data[config_key] = env_value.lower() in ('true', '1', 'yes', 'on')
                        else:
                            config_data[config_key] = value_type(env_value)
                    except (ValueError, TypeError) as e:
                        logger.warning(f"Invalid value for {env_var}: {env_value}, error: {e}")
                else:
                    config_data[mapping] = env_value

        return config_data

    @staticmethod
    def create_default_paper_config() -> PaperBrokerConfig:
        """
        Create default paper broker configuration.

        Returns:
            PaperBrokerConfig: Default configuration
        """
        return PaperBrokerConfig(
            broker_name="DefaultPaperBroker",
            initial_capital=Decimal('100000'),
            commission_per_order=Decimal('20'),
            slippage_buy_pct=Decimal('0.0005'),
            slippage_sell_pct=Decimal('0.0005'),
            use_real_market_data=True,
            simulate_market_hours=True
        )

    @staticmethod
    def create_test_configs() -> Dict[str, BrokerConfig]:
        """
        Create test configurations for different scenarios.

        Returns:
            Dict[str, BrokerConfig]: Test configurations
        """
        configs = {}

        # Standard test config
        configs['standard'] = PaperBrokerConfig(
            broker_name="StandardTest",
            initial_capital=Decimal('100000'),
            commission_per_order=Decimal('20'),
            slippage_buy_pct=Decimal('0.0005'),
            slippage_sell_pct=Decimal('0.0005')
        )

        # High-cost config (for testing cost impact)
        configs['high_cost'] = PaperBrokerConfig(
            broker_name="HighCostTest",
            initial_capital=Decimal('100000'),
            commission_per_order=Decimal('100'),
            slippage_buy_pct=Decimal('0.002'),
            slippage_sell_pct=Decimal('0.002')
        )

        # Low-capital config
        configs['low_capital'] = PaperBrokerConfig(
            broker_name="LowCapitalTest",
            initial_capital=Decimal('10000'),
            commission_per_order=Decimal('20'),
            slippage_buy_pct=Decimal('0.001'),
            slippage_sell_pct=Decimal('0.001')
        )

        # Perfect execution config (no costs)
        configs['perfect'] = PaperBrokerConfig(
            broker_name="PerfectTest",
            initial_capital=Decimal('100000'),
            commission_per_order=Decimal('0'),
            slippage_buy_pct=Decimal('0'),
            slippage_sell_pct=Decimal('0')
        )

        return configs

    @staticmethod
    def validate_config_file(file_path: Union[str, Path]) -> tuple[bool, list[str]]:
        """
        Validate a configuration file without loading it.

        Args:
            file_path: Path to configuration file

        Returns:
            tuple[bool, list[str]]: (is_valid, error_messages)
        """
        try:
            config = ConfigManager.load_from_file(file_path)
            return config.validate()
        except Exception as e:
            return False, [f"File validation error: {str(e)}"]