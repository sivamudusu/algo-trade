"""
Base model configurations and common functionality.
"""

from datetime import datetime, timezone
import pytz
from decimal import Decimal
from typing import Optional

from sqlalchemy import DateTime, func
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import Mapped, mapped_column

# Base class for all models
Base = declarative_base()


class TimestampMixin:
    """Mixin for models that need created_at and updated_at timestamps."""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(pytz.timezone('Asia/Kolkata')),
        nullable=False,
    )
    updated_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(pytz.timezone('Asia/Kolkata')),
        onupdate=lambda: datetime.now(pytz.timezone('Asia/Kolkata')),
        nullable=True,
    )


def get_current_utc_time() -> datetime:
    """Get current IST time for consistent timestamps."""
    return datetime.now(pytz.timezone('Asia/Kolkata'))


def decimal_to_float(value: Optional[Decimal]) -> Optional[float]:
    """Safely convert Decimal to float for JSON serialization."""
    if value is None:
        return None
    return float(value)


def float_to_decimal(value: Optional[float], precision: int = 4) -> Optional[Decimal]:
    """Convert float to Decimal with specified precision."""
    if value is None:
        return None
    return Decimal(str(value)).quantize(Decimal('0.' + '0' * precision))