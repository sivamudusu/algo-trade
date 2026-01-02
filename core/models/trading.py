"""
Core trading models for position, order, and trade management.

These models form the heart of the trading system and are designed with:
- Comprehensive risk controls
- Complete audit trails
- State machine validation
- Performance analysis capabilities
"""

from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base, TimestampMixin


class PositionSide(str, Enum):
    """Position side enumeration."""
    BUY = "BUY"
    SELL = "SELL"


class PositionStatus(str, Enum):
    """Position status enumeration."""
    OPEN = "OPEN"
    CLOSED = "CLOSED"


class OrderSide(str, Enum):
    """Order side enumeration."""
    BUY = "BUY"
    SELL = "SELL"


# Alias for backward compatibility
Side = OrderSide


class OrderType(str, Enum):
    """Order type enumeration."""
    MARKET = "MARKET"
    LIMIT = "LIMIT"
    STOP_LOSS = "STOP_LOSS"


class OrderStatus(str, Enum):
    """Order status enumeration following complete lifecycle."""
    CREATED = "CREATED"
    RISK_APPROVED = "RISK_APPROVED"
    SUBMITTED = "SUBMITTED"
    PARTIALLY_FILLED = "PARTIALLY_FILLED"
    FILLED = "FILLED"
    CANCELLED = "CANCELLED"
    REJECTED = "REJECTED"
    FAILED = "FAILED"


class StrategySignal(str, Enum):
    """Strategy signal types."""
    ENTRY_LONG = "ENTRY_LONG"
    EXIT_TARGET = "EXIT_TARGET"
    EXIT_STOP_LOSS = "EXIT_STOP_LOSS"
    EXIT_TIME = "EXIT_TIME"
    MANUAL_EXIT = "MANUAL_EXIT"


class TradeResult(str, Enum):
    """Trade result classification."""
    WIN = "WIN"
    LOSS = "LOSS"
    BREAKEVEN = "BREAKEVEN"


class ExitReason(str, Enum):
    """Trade exit reason enumeration."""
    TARGET_HIT = "TARGET_HIT"
    STOP_LOSS_HIT = "STOP_LOSS_HIT"
    TIME_BASED_EXIT = "TIME_BASED_EXIT"
    MANUAL_EXIT = "MANUAL_EXIT"
    SYSTEM_HALT = "SYSTEM_HALT"


class Position(Base, TimestampMixin):
    """
    Core position tracking with comprehensive risk controls.

    Each position represents a single trade from entry to exit.
    MVP constraint: Only ONE position can be open at a time.
    """

    __tablename__ = "positions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)

    # Position identification
    symbol: Mapped[str] = mapped_column(String(20), nullable=False)
    side: Mapped[str] = mapped_column(String(10), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)

    # Pricing and PnL
    entry_price: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    current_price: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 4))
    unrealized_pnl: Mapped[Decimal] = mapped_column(
        Numeric(12, 4), default=Decimal("0")
    )
    realized_pnl: Mapped[Decimal] = mapped_column(
        Numeric(12, 4), default=Decimal("0")
    )

    # Strategy context
    strategy_name: Mapped[str] = mapped_column(
        String(50), nullable=False, default="VWAP_MEAN_REVERSION"
    )
    entry_signal_reason: Mapped[Optional[str]] = mapped_column(Text)

    # Risk management (NON-NEGOTIABLE)
    stop_loss_price: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    target_price: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 4))
    max_loss_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 4), nullable=False
    )  # Max allowed loss in currency
    position_size_pct: Mapped[Decimal] = mapped_column(
        Numeric(6, 4), nullable=False
    )  # Position size as % of capital

    # Position lifecycle
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=PositionStatus.OPEN.value
    )
    opened_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    closed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

    # Relationships
    orders: Mapped[list["Order"]] = relationship(
        "Order", back_populates="position", cascade="all, delete-orphan"
    )

    # Constraints
    __table_args__ = (
        CheckConstraint("quantity > 0", name="check_positive_quantity"),
        CheckConstraint("entry_price > 0", name="check_positive_entry_price"),
        CheckConstraint("position_size_pct <= 0.005", name="check_max_position_size"),
        CheckConstraint(
            "side IN ('BUY', 'SELL')", name="check_valid_position_side"
        ),
        CheckConstraint(
            "status IN ('OPEN', 'CLOSED')", name="check_valid_position_status"
        ),
        Index("idx_positions_status", "status", "opened_at"),
        Index("idx_positions_symbol", "symbol", "opened_at"),
    )

    def __repr__(self) -> str:
        return (
            f"<Position({self.symbol}, {self.side}, {self.quantity}@{self.entry_price}, "
            f"Status:{self.status}, PnL:{self.unrealized_pnl})>"
        )

    @property
    def current_value(self) -> Optional[Decimal]:
        """Calculate current position value."""
        if self.current_price is None:
            return None
        return self.current_price * self.quantity

    @property
    def is_risk_compliant(self) -> bool:
        """Check if position complies with all risk rules."""
        return (
            self.position_size_pct <= Decimal("0.005")  # Max 0.5%
            and self.quantity > 0
            and self.stop_loss_price > 0
        )

    def update_unrealized_pnl(self, current_price: Decimal) -> None:
        """Update unrealized PnL based on current market price."""
        self.current_price = current_price
        if self.side == PositionSide.BUY.value:
            self.unrealized_pnl = (current_price - self.entry_price) * self.quantity
        else:  # SELL
            self.unrealized_pnl = (self.entry_price - current_price) * self.quantity


class Order(Base, TimestampMixin):
    """
    Comprehensive order lifecycle management with risk validation.

    Every order must be risk-approved before submission to broker.
    Complete state tracking for performance analysis and debugging.
    """

    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    position_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("positions.id")
    )

    # Order identification
    broker_order_id: Mapped[Optional[str]] = mapped_column(
        String(100)
    )  # External broker ID
    client_order_id: Mapped[str] = mapped_column(
        String(100), nullable=False, unique=True
    )  # Internal tracking ID

    # Order details
    symbol: Mapped[str] = mapped_column(String(20), nullable=False)
    side: Mapped[str] = mapped_column(String(10), nullable=False)
    order_type: Mapped[str] = mapped_column(
        String(20), nullable=False, default=OrderType.MARKET.value
    )
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    price: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(12, 4)
    )  # NULL for market orders
    filled_quantity: Mapped[int] = mapped_column(Integer, default=0)
    filled_price: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(12, 4)
    )  # Average fill price

    # Order lifecycle
    status: Mapped[str] = mapped_column(
        String(30), nullable=False, default=OrderStatus.CREATED.value
    )

    # Risk validation (CRITICAL)
    risk_approved: Mapped[bool] = mapped_column(Boolean, default=False)
    risk_approval_reason: Mapped[Optional[str]] = mapped_column(Text)
    risk_rejected_reason: Mapped[Optional[str]] = mapped_column(Text)

    # Execution context
    strategy_signal: Mapped[Optional[str]] = mapped_column(
        String(50)
    )  # ENTRY_LONG, EXIT_TARGET, etc.
    execution_reason: Mapped[Optional[str]] = mapped_column(Text)

    # Cost breakdown
    brokerage_amount: Mapped[Decimal] = mapped_column(
        Numeric(10, 4), default=Decimal("0")
    )
    tax_amount: Mapped[Decimal] = mapped_column(Numeric(10, 4), default=Decimal("0"))
    slippage_amount: Mapped[Decimal] = mapped_column(
        Numeric(10, 4), default=Decimal("0")
    )
    total_cost: Mapped[Decimal] = mapped_column(
        Numeric(12, 4), default=Decimal("0")
    )

    # Performance tracking timestamps
    submitted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    filled_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

    # Relationships
    position: Mapped[Optional["Position"]] = relationship("Position", back_populates="orders")

    # Constraints
    __table_args__ = (
        CheckConstraint("quantity > 0", name="check_positive_order_quantity"),
        CheckConstraint(
            "filled_quantity >= 0", name="check_non_negative_filled_quantity"
        ),
        CheckConstraint(
            "filled_quantity <= quantity", name="check_filled_not_exceed_quantity"
        ),
        CheckConstraint("side IN ('BUY', 'SELL')", name="check_valid_order_side"),
        CheckConstraint(
            "order_type IN ('MARKET', 'LIMIT', 'STOP_LOSS')",
            name="check_valid_order_type",
        ),
        CheckConstraint(
            """status IN ('CREATED', 'RISK_APPROVED', 'SUBMITTED',
                           'PARTIALLY_FILLED', 'FILLED', 'CANCELLED',
                           'REJECTED', 'FAILED')""",
            name="check_valid_order_status",
        ),
        Index("idx_orders_status", "status", "created_at"),
        Index("idx_orders_position", "position_id"),
        Index("idx_orders_client_id", "client_order_id"),
    )

    def __repr__(self) -> str:
        return (
            f"<Order({self.client_order_id}, {self.symbol}, {self.side}, "
            f"{self.quantity}@{self.price}, Status:{self.status})>"
        )

    @property
    def is_risk_approved(self) -> bool:
        """Check if order has passed risk validation."""
        return self.risk_approved and self.status in [
            OrderStatus.RISK_APPROVED.value,
            OrderStatus.SUBMITTED.value,
            OrderStatus.PARTIALLY_FILLED.value,
            OrderStatus.FILLED.value,
        ]

    @property
    def is_filled(self) -> bool:
        """Check if order is completely filled."""
        return self.status == OrderStatus.FILLED.value and self.filled_quantity == self.quantity

    @property
    def fill_percentage(self) -> float:
        """Calculate fill percentage."""
        if self.quantity == 0:
            return 0.0
        return (self.filled_quantity / self.quantity) * 100

    def can_be_cancelled(self) -> bool:
        """Check if order can be cancelled."""
        return self.status in [
            OrderStatus.CREATED.value,
            OrderStatus.RISK_APPROVED.value,
            OrderStatus.SUBMITTED.value,
            OrderStatus.PARTIALLY_FILLED.value,
        ]


class Trade(Base, TimestampMixin):
    """
    Completed trade with comprehensive PnL analysis.

    Created when a position is closed. Contains full cost breakdown
    and performance metrics for strategy analysis.
    """

    __tablename__ = "trades"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    position_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("positions.id"), nullable=False
    )
    entry_order_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("orders.id"), nullable=False
    )
    exit_order_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("orders.id"), nullable=False
    )

    # Trade summary
    symbol: Mapped[str] = mapped_column(String(20), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    entry_price: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    exit_price: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)

    # PnL breakdown
    gross_pnl: Mapped[Decimal] = mapped_column(
        Numeric(12, 4), nullable=False
    )  # Before costs
    total_costs: Mapped[Decimal] = mapped_column(
        Numeric(12, 4), nullable=False
    )  # Brokerage + taxes + slippage
    net_pnl: Mapped[Decimal] = mapped_column(
        Numeric(12, 4), nullable=False
    )  # After all costs
    pnl_percentage: Mapped[Decimal] = mapped_column(
        Numeric(8, 4), nullable=False
    )  # Net PnL as % of capital risked

    # Trade classification
    trade_result: Mapped[str] = mapped_column(String(10), nullable=False)
    exit_reason: Mapped[str] = mapped_column(String(30), nullable=False)

    # Strategy context
    strategy_name: Mapped[str] = mapped_column(
        String(50), nullable=False, default="VWAP_MEAN_REVERSION"
    )
    # entry_signal_details stored as JSON for flexibility

    # Timing analysis
    hold_duration_minutes: Mapped[Optional[int]] = mapped_column(Integer)
    entry_time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    exit_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    trading_session_date: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )

    # Constraints
    __table_args__ = (
        CheckConstraint("quantity > 0", name="check_positive_trade_quantity"),
        CheckConstraint("entry_price > 0", name="check_positive_entry_price"),
        CheckConstraint("exit_price > 0", name="check_positive_exit_price"),
        CheckConstraint(
            "trade_result IN ('WIN', 'LOSS', 'BREAKEVEN')",
            name="check_valid_trade_result",
        ),
        CheckConstraint(
            """exit_reason IN ('TARGET_HIT', 'STOP_LOSS_HIT', 'TIME_BASED_EXIT',
                               'MANUAL_EXIT', 'SYSTEM_HALT')""",
            name="check_valid_exit_reason",
        ),
        Index("idx_trades_session_date", "trading_session_date"),
        Index("idx_trades_result", "trade_result", "trading_session_date"),
        Index("idx_trades_symbol", "symbol", "trading_session_date"),
    )

    def __repr__(self) -> str:
        return (
            f"<Trade({self.symbol}, {self.quantity}, "
            f"{self.entry_price}->{self.exit_price}, "
            f"PnL:{self.net_pnl}, Result:{self.trade_result})>"
        )

    @property
    def return_percentage(self) -> float:
        """Calculate return percentage on trade."""
        return float((self.exit_price - self.entry_price) / self.entry_price * 100)

    @property
    def risk_reward_ratio(self) -> Optional[float]:
        """Calculate risk-reward ratio if it was a winning trade."""
        if self.trade_result != TradeResult.WIN.value:
            return None
        # This would require stop-loss distance calculation
        return None  # Implementation depends on risk calculation

    def calculate_metrics(self) -> dict:
        """Return comprehensive trade metrics."""
        return {
            "gross_return_pct": self.return_percentage,
            "net_return_pct": float(self.pnl_percentage),
            "hold_time_minutes": self.hold_duration_minutes,
            "cost_impact_pct": float(self.total_costs / (self.entry_price * self.quantity) * 100),
            "trade_result": self.trade_result,
            "exit_reason": self.exit_reason,
        }