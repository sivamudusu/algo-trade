"""
Risk management models for comprehensive capital protection.

These models enforce the MOST CRITICAL aspect of the trading system:
- Daily loss limits (1% max)
- Position sizing constraints (0.5% max per trade)
- Trade count limits (3 max per day)
- Complete audit trail of all risk events
"""

from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy import JSON
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, TimestampMixin


class RiskEventType(str, Enum):
    """Risk event type enumeration."""
    DAILY_LIMIT_WARNING = "DAILY_LIMIT_WARNING"
    DAILY_LIMIT_BREACH = "DAILY_LIMIT_BREACH"
    POSITION_SIZE_VIOLATION = "POSITION_SIZE_VIOLATION"
    MAX_TRADES_EXCEEDED = "MAX_TRADES_EXCEEDED"
    SYSTEM_HALT_TRIGGERED = "SYSTEM_HALT_TRIGGERED"
    MANUAL_OVERRIDE = "MANUAL_OVERRIDE"
    RISK_MANAGER_STARTED = "RISK_MANAGER_STARTED"
    RISK_MANAGER_STOPPED = "RISK_MANAGER_STOPPED"
    TRADE_EXECUTED = "TRADE_EXECUTED"


class RiskEventSeverity(str, Enum):
    """Risk event severity levels."""
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"


class DailyRiskSummary(Base, TimestampMixin):
    """
    Daily risk tracking and limits enforcement.

    This is the MOST CRITICAL table in the system. It enforces:
    - Maximum daily loss (1% of starting capital)
    - Position sizing limits (0.5% per trade)
    - Trade count limits (3 per day)
    - Automatic algo disabling when limits breached
    """

    __tablename__ = "daily_risk_summary"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    trading_date: Mapped[date] = mapped_column(Date, nullable=False, unique=True)

    # Position limits (HARD CONSTRAINTS)
    trades_taken: Mapped[int] = mapped_column(Integer, default=0)
    max_trades_allowed: Mapped[int] = mapped_column(Integer, default=3)

    # PnL tracking
    realized_pnl: Mapped[Decimal] = mapped_column(
        Numeric(12, 4), default=Decimal("0")
    )
    unrealized_pnl: Mapped[Decimal] = mapped_column(
        Numeric(12, 4), default=Decimal("0")
    )
    total_pnl: Mapped[Decimal] = mapped_column(Numeric(12, 4), default=Decimal("0"))

    # Risk metrics (NON-NEGOTIABLE)
    capital_at_start: Mapped[Decimal] = mapped_column(
        Numeric(15, 2), nullable=False
    )  # Starting capital for the day
    current_capital: Mapped[Decimal] = mapped_column(
        Numeric(15, 2), nullable=False
    )  # Current capital including PnL
    daily_loss_limit: Mapped[Decimal] = mapped_column(
        Numeric(12, 4), nullable=False
    )  # 1% of starting capital
    max_position_size: Mapped[Decimal] = mapped_column(
        Numeric(12, 4), nullable=False
    )  # 0.5% of capital per trade

    # Risk violations (TRIGGERS SYSTEM HALT)
    daily_limit_breached: Mapped[bool] = mapped_column(Boolean, default=False)
    algo_disabled: Mapped[bool] = mapped_column(Boolean, default=False)
    risk_violation_reason: Mapped[Optional[str]] = mapped_column(Text)

    # System state
    trading_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    last_updated: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )

    def __repr__(self) -> str:
        return (
            f"<DailyRiskSummary({self.trading_date}, "
            f"Trades:{self.trades_taken}/{self.max_trades_allowed}, "
            f"PnL:{self.total_pnl}, Enabled:{self.trading_enabled})>"
        )

    @property
    def daily_loss_pct(self) -> float:
        """Calculate current daily loss as percentage of starting capital."""
        if self.capital_at_start == 0:
            return 0.0
        return float(self.total_pnl / self.capital_at_start * 100)

    @property
    def remaining_trades(self) -> int:
        """Number of trades remaining for the day."""
        return max(0, self.max_trades_allowed - self.trades_taken)

    @property
    def loss_buffer_remaining(self) -> Decimal:
        """Amount of loss buffer remaining before hitting daily limit."""
        return self.daily_loss_limit + self.total_pnl  # total_pnl is negative for losses

    @property
    def is_at_daily_limit(self) -> bool:
        """Check if daily loss limit has been reached."""
        return self.total_pnl <= -self.daily_loss_limit

    @property
    def is_at_trade_limit(self) -> bool:
        """Check if maximum trades for the day have been reached."""
        return self.trades_taken >= self.max_trades_allowed

    def can_take_new_position(self, position_size: Decimal) -> tuple[bool, str]:
        """
        Comprehensive check if new position can be taken.

        Returns:
            tuple: (can_trade: bool, reason: str)
        """
        if not self.trading_enabled:
            return False, "Trading is disabled"

        if self.algo_disabled:
            return False, "Algorithm disabled due to risk violation"

        if self.is_at_trade_limit:
            return False, f"Maximum trades ({self.max_trades_allowed}) reached for the day"

        if self.is_at_daily_limit:
            return False, f"Daily loss limit (-{self.daily_loss_limit}) breached"

        if position_size > self.max_position_size:
            return False, f"Position size ({position_size}) exceeds limit ({self.max_position_size})"

        # Check if potential loss would breach daily limit
        potential_total_loss = abs(self.total_pnl) + position_size
        if potential_total_loss > self.daily_loss_limit:
            return False, "Position would risk exceeding daily loss limit"

        return True, "Risk check passed"

    def update_pnl(self, realized_pnl_change: Decimal, unrealized_pnl_total: Decimal) -> None:
        """
        Update PnL and check for risk violations.

        Args:
            realized_pnl_change: Change in realized PnL (can be negative)
            unrealized_pnl_total: Current total unrealized PnL
        """
        self.realized_pnl += realized_pnl_change
        self.unrealized_pnl = unrealized_pnl_total
        self.total_pnl = self.realized_pnl + self.unrealized_pnl
        self.current_capital = self.capital_at_start + self.total_pnl

        # Check for daily limit breach
        if self.total_pnl <= -self.daily_loss_limit and not self.daily_limit_breached:
            self.daily_limit_breached = True
            self.algo_disabled = True
            self.trading_enabled = False
            self.risk_violation_reason = f"Daily loss limit breached: {self.total_pnl}"

        self.last_updated = datetime.now()

    def increment_trade_count(self) -> bool:
        """
        Increment trade count and check limits.

        Returns:
            bool: True if trade count is within limits
        """
        self.trades_taken += 1
        self.last_updated = datetime.now()

        if self.trades_taken > self.max_trades_allowed:
            self.algo_disabled = True
            self.trading_enabled = False
            self.risk_violation_reason = f"Max trades exceeded: {self.trades_taken}"
            return False

        return True


class RiskEvent(Base, TimestampMixin):
    """
    Comprehensive audit log of all risk management events.

    Every risk-related decision, warning, or violation is logged here
    for debugging, compliance, and system analysis.
    """

    __tablename__ = "risk_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)

    # Event classification
    event_type: Mapped[str] = mapped_column(String(50), nullable=False)
    severity: Mapped[str] = mapped_column(String(20), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)

    # Additional context data (flexible JSON storage)
    context_data: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)

    # Related entities (for traceability)
    position_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    order_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    trading_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    # Constraints
    __table_args__ = (
        CheckConstraint(
            """event_type IN ('DAILY_LIMIT_WARNING', 'DAILY_LIMIT_BREACH',
                             'POSITION_SIZE_VIOLATION', 'MAX_TRADES_EXCEEDED',
                             'SYSTEM_HALT_TRIGGERED', 'MANUAL_OVERRIDE',
                             'RISK_MANAGER_STARTED', 'RISK_MANAGER_STOPPED',
                             'TRADE_EXECUTED')""",
            name="check_valid_event_type",
        ),
        CheckConstraint(
            "severity IN ('INFO', 'WARNING', 'ERROR', 'CRITICAL')",
            name="check_valid_severity",
        ),
        Index("idx_risk_events_type", "event_type", "created_at"),
        Index("idx_risk_events_date", "trading_date", "severity"),
    )

    def __repr__(self) -> str:
        return (
            f"<RiskEvent({self.event_type}, {self.severity}, "
            f"{self.created_at.strftime('%H:%M:%S')})>"
        )

    @classmethod
    def create_warning(
        cls,
        message: str,
        context: Optional[dict] = None,
        position_id: Optional[int] = None,
        order_id: Optional[int] = None,
    ) -> "RiskEvent":
        """Create a warning-level risk event."""
        return cls(
            event_type=RiskEventType.DAILY_LIMIT_WARNING.value,
            severity=RiskEventSeverity.WARNING.value,
            message=message,
            context_data=context,
            position_id=position_id,
            order_id=order_id,
        )

    @classmethod
    def create_critical(
        cls,
        event_type,  # Can be RiskEventType enum or string
        message: str,
        context: Optional[dict] = None,
        position_id: Optional[int] = None,
        order_id: Optional[int] = None,
    ) -> "RiskEvent":
        """Create a critical-level risk event."""
        # Handle both enum and string inputs
        event_type_value = event_type.value if hasattr(event_type, 'value') else str(event_type)

        return cls(
            event_type=event_type_value,
            severity=RiskEventSeverity.CRITICAL.value,
            message=message,
            context_data=context,
            position_id=position_id,
            order_id=order_id,
        )

    @property
    def is_critical(self) -> bool:
        """Check if this is a critical risk event."""
        return self.severity == RiskEventSeverity.CRITICAL.value

    @property
    def requires_immediate_action(self) -> bool:
        """Check if this event requires immediate intervention."""
        critical_events = [
            RiskEventType.DAILY_LIMIT_BREACH.value,
            RiskEventType.SYSTEM_HALT_TRIGGERED.value,
            RiskEventType.MAX_TRADES_EXCEEDED.value,
        ]
        return self.event_type in critical_events and self.is_critical