"""
System configuration and health monitoring models.

These models manage:
- System configuration parameters
- Component health monitoring
- Performance tracking
- System state management
"""

from datetime import datetime
from enum import Enum
from typing import Optional, Union

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, TimestampMixin


class ConfigType(str, Enum):
    """Configuration value type enumeration."""
    STRING = "STRING"
    INTEGER = "INTEGER"
    DECIMAL = "DECIMAL"
    BOOLEAN = "BOOLEAN"
    JSON = "JSON"


class SystemStatus(str, Enum):
    """System component status enumeration."""
    HEALTHY = "HEALTHY"
    WARNING = "WARNING"
    CRITICAL = "CRITICAL"
    DOWN = "DOWN"


class SystemConfig(Base, TimestampMixin):
    """
    System configuration parameters management.

    Stores all configurable parameters for the trading system.
    Changes are tracked with timestamps for audit purposes.
    """

    __tablename__ = "system_config"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)

    # Configuration key-value
    config_key: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    config_value: Mapped[str] = mapped_column(Text, nullable=False)
    config_type: Mapped[str] = mapped_column(String(20), nullable=False)

    # Metadata
    description: Mapped[Optional[str]] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    # Constraints
    __table_args__ = (
        CheckConstraint(
            "config_type IN ('STRING', 'INTEGER', 'DECIMAL', 'BOOLEAN', 'JSON')",
            name="check_valid_config_type",
        ),
    )

    def __repr__(self) -> str:
        return f"<SystemConfig({self.config_key}={self.config_value}, {self.config_type})>"

    def get_typed_value(self) -> Union[str, int, float, bool, dict]:
        """Return the configuration value in its proper type."""
        if self.config_type == ConfigType.STRING.value:
            return self.config_value
        elif self.config_type == ConfigType.INTEGER.value:
            return int(self.config_value)
        elif self.config_type == ConfigType.DECIMAL.value:
            return float(self.config_value)
        elif self.config_type == ConfigType.BOOLEAN.value:
            return self.config_value.lower() in ("true", "1", "yes", "on")
        elif self.config_type == ConfigType.JSON.value:
            import json
            return json.loads(self.config_value)
        else:
            return self.config_value

    def update_value(self, new_value: Union[str, int, float, bool, dict]) -> None:
        """Update configuration value with proper type conversion."""
        if self.config_type == ConfigType.JSON.value:
            import json
            self.config_value = json.dumps(new_value)
        elif self.config_type == ConfigType.BOOLEAN.value:
            self.config_value = str(bool(new_value)).lower()
        else:
            self.config_value = str(new_value)

    @classmethod
    def get_default_configs(cls) -> list[dict]:
        """Return default system configuration."""
        return [
            {
                "config_key": "RISK_PER_TRADE_PCT",
                "config_value": "0.005",
                "config_type": ConfigType.DECIMAL.value,
                "description": "Maximum risk per trade as percentage of capital (0.5%)",
            },
            {
                "config_key": "MAX_DAILY_LOSS_PCT",
                "config_value": "0.02",
                "config_type": ConfigType.DECIMAL.value,
                "description": "Maximum daily loss as percentage of capital (2%)",
            },
            {
                "config_key": "MAX_TRADES_PER_DAY",
                "config_value": "3",
                "config_type": ConfigType.INTEGER.value,
                "description": "Maximum number of trades allowed per day",
            },
            {
                "config_key": "TRADING_START_TIME",
                "config_value": "09:30:00",
                "config_type": ConfigType.STRING.value,
                "description": "Trading session start time (IST)",
            },
            {
                "config_key": "TRADING_END_TIME",
                "config_value": "15:30:00",
                "config_type": ConfigType.STRING.value,
                "description": "Trading session end time (IST)",
            },
            {
                "config_key": "SQUARE_OFF_TIME",
                "config_value": "15:20:00",
                "config_type": ConfigType.STRING.value,
                "description": "Forced square-off time (IST)",
            },
            {
                "config_key": "SLIPPAGE_PCT",
                "config_value": "0.0005",
                "config_type": ConfigType.DECIMAL.value,
                "description": "Expected slippage percentage (0.05%)",
            },
            {
                "config_key": "BROKERAGE_PER_ORDER",
                "config_value": "20.0",
                "config_type": ConfigType.DECIMAL.value,
                "description": "Brokerage cost per order (INR)",
            },
            {
                "config_key": "STRATEGY_ENABLED",
                "config_value": "true",
                "config_type": ConfigType.BOOLEAN.value,
                "description": "Whether strategy execution is enabled",
            },
            {
                "config_key": "VWAP_DEVIATION_THRESHOLD",
                "config_value": "1.0",
                "config_type": ConfigType.DECIMAL.value,
                "description": "VWAP deviation threshold for entry signals (%)",
            },
            {
                "config_key": "VOLUME_MULTIPLIER_THRESHOLD",
                "config_value": "1.5",
                "config_type": ConfigType.DECIMAL.value,
                "description": "Volume multiplier threshold for entry signals",
            },
            {
                "config_key": "STOP_LOSS_PCT",
                "config_value": "0.5",
                "config_type": ConfigType.DECIMAL.value,
                "description": "Stop loss percentage below entry price",
            },
        ]


class SystemHealth(Base):
    """
    System component health monitoring.

    Tracks the health status of all system components for
    operational monitoring and alerting.
    """

    __tablename__ = "system_health"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)

    # Component identification
    component: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)

    # Health status
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    message: Mapped[Optional[str]] = mapped_column(Text)

    # Performance metrics
    response_time_ms: Mapped[Optional[int]] = mapped_column(Integer)

    # Monitoring
    last_check: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )

    # Constraints
    __table_args__ = (
        CheckConstraint(
            "status IN ('HEALTHY', 'WARNING', 'CRITICAL', 'DOWN')",
            name="check_valid_system_status",
        ),
    )

    def __repr__(self) -> str:
        return f"<SystemHealth({self.component}: {self.status})>"

    @property
    def is_healthy(self) -> bool:
        """Check if component is in healthy state."""
        return self.status == SystemStatus.HEALTHY.value

    @property
    def needs_attention(self) -> bool:
        """Check if component needs immediate attention."""
        return self.status in [SystemStatus.CRITICAL.value, SystemStatus.DOWN.value]

    def update_status(
        self,
        status,  # Can be SystemStatus enum or string
        message: Optional[str] = None,
        response_time_ms: Optional[int] = None,
    ) -> None:
        """Update component health status."""
        # Handle both enum and string inputs
        status_value = status.value if hasattr(status, 'value') else str(status)

        self.status = status_value
        self.message = message
        if response_time_ms is not None:
            self.response_time_ms = response_time_ms
        self.last_check = datetime.now()

    @classmethod
    def get_default_components(cls) -> list[dict]:
        """Return default system components to monitor."""
        return [
            {
                "component": "market_data_service",
                "status": SystemStatus.DOWN.value,
                "message": "Not initialized",
            },
            {
                "component": "risk_manager",
                "status": SystemStatus.DOWN.value,
                "message": "Not initialized",
            },
            {
                "component": "strategy_engine",
                "status": SystemStatus.DOWN.value,
                "message": "Not initialized",
            },
            {
                "component": "execution_engine",
                "status": SystemStatus.DOWN.value,
                "message": "Not initialized",
            },
            {
                "component": "broker_api",
                "status": SystemStatus.DOWN.value,
                "message": "Not initialized",
            },
            {
                "component": "database_connection",
                "status": SystemStatus.DOWN.value,
                "message": "Not initialized",
            },
        ]

    @classmethod
    def check_system_wide_health(cls, session) -> dict:
        """
        Check overall system health status.

        Returns:
            dict: System health summary
        """
        all_components = session.query(cls).all()

        health_summary = {
            "overall_status": "UNKNOWN",
            "total_components": len(all_components),
            "healthy_components": 0,
            "warning_components": 0,
            "critical_components": 0,
            "down_components": 0,
            "components": {},
        }

        for component in all_components:
            health_summary["components"][component.component] = {
                "status": component.status,
                "message": component.message,
                "last_check": component.last_check.isoformat(),
                "response_time_ms": component.response_time_ms,
            }

            # Count by status
            if component.status == SystemStatus.HEALTHY.value:
                health_summary["healthy_components"] += 1
            elif component.status == SystemStatus.WARNING.value:
                health_summary["warning_components"] += 1
            elif component.status == SystemStatus.CRITICAL.value:
                health_summary["critical_components"] += 1
            elif component.status == SystemStatus.DOWN.value:
                health_summary["down_components"] += 1

        # Determine overall status
        if health_summary["critical_components"] > 0 or health_summary["down_components"] > 0:
            health_summary["overall_status"] = "CRITICAL"
        elif health_summary["warning_components"] > 0:
            health_summary["overall_status"] = "WARNING"
        elif health_summary["healthy_components"] == health_summary["total_components"]:
            health_summary["overall_status"] = "HEALTHY"
        else:
            health_summary["overall_status"] = "UNKNOWN"

        return health_summary