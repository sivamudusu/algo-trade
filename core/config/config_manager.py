"""
Central configuration management system.

Manages all system configuration with hierarchy:
1. Environment variables (highest priority)
2. Database configuration
3. Default values (fallback)

Critical for risk management and trading parameters.
"""

import os
from decimal import Decimal
from typing import Any, Dict, Optional, Union
from datetime import time

from sqlalchemy.orm import Session

from ..database import db_manager
from ..models.system import SystemConfig


class ConfigManager:
    """
    Centralized configuration management.

    Provides type-safe access to configuration values with fallbacks.
    Configuration hierarchy: ENV vars > Database > Defaults
    """

    def __init__(self):
        """Initialize configuration manager."""
        self._cache = {}
        self._cache_loaded = False

    def _load_cache(self) -> None:
        """Load configuration from database into cache."""
        if self._cache_loaded:
            return

        try:
            # Check if database is initialized
            if db_manager.engine is None:
                # Database not initialized yet, skip cache loading
                return

            with db_manager.get_session() as session:
                configs = session.query(SystemConfig).filter_by(is_active=True).all()

                for config in configs:
                    self._cache[config.config_key] = {
                        'value': config.config_value,
                        'type': config.config_type,
                        'description': config.description
                    }

                self._cache_loaded = True

        except Exception as e:
            # Silently skip database loading if not available
            # Will fall back to environment variables and defaults
            pass

    def get(
        self,
        key: str,
        default: Any = None,
        config_type: Optional[str] = None
    ) -> Any:
        """
        Get configuration value with type conversion.

        Args:
            key: Configuration key
            default: Default value if not found
            config_type: Type for conversion ('STRING', 'INTEGER', 'DECIMAL', 'BOOLEAN', 'JSON')

        Returns:
            Configuration value with proper type
        """
        # 1. Check environment variables first (highest priority)
        env_value = os.getenv(key)
        if env_value is not None:
            return self._convert_value(env_value, config_type or 'STRING')

        # 2. Load from database cache
        self._load_cache()

        if key in self._cache:
            cache_entry = self._cache[key]
            return self._convert_value(cache_entry['value'], cache_entry['type'])

        # 3. Return default value
        return default

    def _convert_value(self, value: str, value_type: str) -> Union[str, int, float, bool, dict]:
        """
        Convert string value to specified type.

        Args:
            value: String value to convert
            value_type: Target type

        Returns:
            Converted value
        """
        if value_type == 'STRING':
            return value
        elif value_type == 'INTEGER':
            return int(value)
        elif value_type == 'DECIMAL':
            return float(value)
        elif value_type == 'BOOLEAN':
            return value.lower() in ('true', '1', 'yes', 'on')
        elif value_type == 'JSON':
            import json
            return json.loads(value)
        else:
            return value

    def update(self, key: str, value: Any, description: Optional[str] = None) -> bool:
        """
        Update configuration value in database.

        Args:
            key: Configuration key
            value: New value
            description: Optional description

        Returns:
            bool: True if update successful
        """
        try:
            with db_manager.get_session() as session:
                config = session.query(SystemConfig).filter_by(config_key=key).first()

                if config:
                    # Update existing configuration
                    config.update_value(value)
                    if description:
                        config.description = description
                else:
                    # Create new configuration
                    config_type = self._infer_type(value)
                    config = SystemConfig(
                        config_key=key,
                        config_value=str(value),
                        config_type=config_type,
                        description=description or f"Configuration for {key}"
                    )
                    session.add(config)

                session.commit()

                # Update cache
                self._cache[key] = {
                    'value': str(value),
                    'type': config.config_type,
                    'description': config.description
                }

                return True

        except Exception as e:
            print(f"❌ Failed to update config {key}: {e}")
            return False

    def _infer_type(self, value: Any) -> str:
        """Infer configuration type from value."""
        if isinstance(value, bool):
            return 'BOOLEAN'
        elif isinstance(value, int):
            return 'INTEGER'
        elif isinstance(value, (float, Decimal)):
            return 'DECIMAL'
        elif isinstance(value, dict):
            return 'JSON'
        else:
            return 'STRING'

    def get_all(self) -> Dict[str, Any]:
        """
        Get all configuration values.

        Returns:
            dict: All configuration key-value pairs
        """
        self._load_cache()

        result = {}
        for key, cache_entry in self._cache.items():
            result[key] = self._convert_value(cache_entry['value'], cache_entry['type'])

        return result

    def refresh_cache(self) -> None:
        """Force refresh of configuration cache."""
        self._cache.clear()
        self._cache_loaded = False
        self._load_cache()

    def validate_config(self) -> Dict[str, Any]:
        """
        Validate current configuration for completeness and correctness.

        Returns:
            dict: Validation report
        """
        required_configs = [
            'RISK_PER_TRADE_PCT',
            'MAX_DAILY_LOSS_PCT',
            'MAX_TRADES_PER_DAY',
            'TRADING_START_TIME',
            'TRADING_END_TIME',
            'SLIPPAGE_PCT',
            'BROKERAGE_PER_ORDER'
        ]

        validation_report = {
            'valid': True,
            'missing_configs': [],
            'invalid_configs': [],
            'warnings': []
        }

        for config_key in required_configs:
            value = self.get(config_key)

            if value is None:
                validation_report['missing_configs'].append(config_key)
                validation_report['valid'] = False
            else:
                # Validate specific configurations
                if config_key == 'RISK_PER_TRADE_PCT':
                    if not (0 < value <= 0.01):  # Max 1% per trade
                        validation_report['invalid_configs'].append(
                            f"{config_key}: {value} should be between 0 and 0.01"
                        )
                        validation_report['valid'] = False

                elif config_key == 'MAX_DAILY_LOSS_PCT':
                    if not (0 < value <= 0.05):  # Max 5% daily loss
                        validation_report['invalid_configs'].append(
                            f"{config_key}: {value} should be between 0 and 0.05"
                        )
                        validation_report['valid'] = False

                elif config_key == 'MAX_TRADES_PER_DAY':
                    if not (1 <= value <= 10):
                        validation_report['invalid_configs'].append(
                            f"{config_key}: {value} should be between 1 and 10"
                        )
                        validation_report['valid'] = False

        # Additional validations
        risk_per_trade = self.get('RISK_PER_TRADE_PCT', 0.005)
        daily_loss_limit = self.get('MAX_DAILY_LOSS_PCT', 0.02)
        max_trades = self.get('MAX_TRADES_PER_DAY', 3)

        # Warn if max potential loss exceeds daily limit
        max_potential_loss = risk_per_trade * max_trades
        if max_potential_loss > daily_loss_limit:
            validation_report['warnings'].append(
                f"Max potential loss ({max_potential_loss:.3f}) exceeds daily limit ({daily_loss_limit:.3f})"
            )

        return validation_report


# Global configuration manager instance
_config_manager = ConfigManager()


def get_config(key: str, default: Any = None, config_type: Optional[str] = None) -> Any:
    """
    Convenience function to get configuration value.

    Args:
        key: Configuration key
        default: Default value
        config_type: Type for conversion

    Returns:
        Configuration value
    """
    return _config_manager.get(key, default, config_type)


def update_config(key: str, value: Any, description: Optional[str] = None) -> bool:
    """
    Convenience function to update configuration.

    Args:
        key: Configuration key
        value: New value
        description: Optional description

    Returns:
        bool: Success status
    """
    return _config_manager.update(key, value, description)


def validate_configuration() -> Dict[str, Any]:
    """
    Validate current system configuration.

    Returns:
        dict: Validation report
    """
    return _config_manager.validate_config()


def refresh_configuration() -> None:
    """Force refresh of configuration cache."""
    _config_manager.refresh_cache()


def print_configuration() -> None:
    """Print current configuration in readable format."""
    from ..database import db_manager

    print("\n" + "="*60)
    print("CURRENT SYSTEM CONFIGURATION")
    print("="*60)

    # Check if database is available
    if db_manager.engine is None:
        print("⚠️  Database not initialized - showing environment/default values only")
        print()

    configs = _config_manager.get_all()

    if configs:
        for key, value in sorted(configs.items()):
            print(f"{key:25} = {value}")
    else:
        # Show default configuration when database is not available
        default_configs = {
            'RISK_PER_TRADE_PCT': '0.005 (0.5%)',
            'MAX_DAILY_LOSS_PCT': '0.02 (2%)',
            'MAX_TRADES_PER_DAY': '3',
            'TRADING_START_TIME': '09:30:00',
            'TRADING_END_TIME': '15:30:00',
            'SQUARE_OFF_TIME': '15:20:00',
            'SLIPPAGE_PCT': '0.0005 (0.05%)',
            'BROKERAGE_PER_ORDER': '20.0 INR',
            'STRATEGY_ENABLED': 'true'
        }

        print("Default Configuration Values:")
        for key, value in default_configs.items():
            print(f"{key:25} = {value}")

    print("="*60)

    # Print validation status only if database is available
    if db_manager.engine is not None:
        validation = validate_configuration()
        if validation['valid']:
            print("✅ Configuration validation: PASSED")
        else:
            print("❌ Configuration validation: FAILED")

            if validation['missing_configs']:
                print("\n🚨 Missing configurations:")
                for config in validation['missing_configs']:
                    print(f"  • {config}")

            if validation['invalid_configs']:
                print("\n⚠️  Invalid configurations:")
                for config in validation['invalid_configs']:
                    print(f"  • {config}")

            if validation['warnings']:
                print("\n💡 Warnings:")
                for warning in validation['warnings']:
                    print(f"  • {warning}")
    else:
        print("ℹ️  Run 'python init_project.py' to initialize database and load full configuration")

    print("="*60)