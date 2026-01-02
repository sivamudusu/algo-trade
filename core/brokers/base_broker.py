"""
Base Broker - Abstract Interface for All Broker Implementations.

This module defines the standard interface that all broker implementations must follow,
ensuring consistent behavior across paper trading, live brokers, and future integrations.

Key Features:
- Abstract base class with required methods
- Standardized order placement and monitoring
- Consistent error handling
- Portfolio state access
- Connection management
- Order status tracking

Design Principles:
- Interface segregation: Clean, focused interface
- Error consistency: Standardized error responses
- Real-time support: Order status monitoring capabilities
- Extensibility: Easy to add new broker implementations
"""

import logging
from abc import ABC, abstractmethod
from datetime import datetime
from decimal import Decimal
from typing import Dict, List, Optional, Any
from dataclasses import dataclass
from enum import Enum

from core.models.trading import OrderStatus, OrderType, Side

logger = logging.getLogger(__name__)


class BrokerError(Exception):
    """Base exception for broker-related errors."""

    def __init__(self, message: str, error_code: Optional[str] = None, details: Optional[Dict] = None):
        self.message = message
        self.error_code = error_code
        self.details = details or {}
        super().__init__(self.message)


class ConnectionStatus(Enum):
    """Broker connection status enumeration."""
    DISCONNECTED = "disconnected"
    CONNECTING = "connecting"
    CONNECTED = "connected"
    RECONNECTING = "reconnecting"
    FAILED = "failed"


@dataclass
class OrderExecutionResult:
    """Result of order execution attempt."""
    success: bool
    broker_order_id: Optional[str]
    status: OrderStatus
    message: str
    timestamp: datetime
    details: Dict[str, Any]

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary representation."""
        return {
            'success': self.success,
            'broker_order_id': self.broker_order_id,
            'status': self.status.value if self.status else None,
            'message': self.message,
            'timestamp': self.timestamp.isoformat(),
            'details': self.details
        }


@dataclass
class OrderStatusResult:
    """Result of order status query."""
    status: OrderStatus
    filled_quantity: int
    filled_price: Optional[Decimal]
    remaining_quantity: int
    average_price: Optional[Decimal]
    last_update: datetime
    reason: Optional[str] = None
    details: Dict[str, Any] = None

    def __post_init__(self):
        if self.details is None:
            self.details = {}

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary representation."""
        return {
            'status': self.status.value,
            'filled_quantity': self.filled_quantity,
            'filled_price': float(self.filled_price) if self.filled_price else None,
            'remaining_quantity': self.remaining_quantity,
            'average_price': float(self.average_price) if self.average_price else None,
            'last_update': self.last_update.isoformat(),
            'reason': self.reason,
            'details': self.details
        }


@dataclass
class PortfolioPosition:
    """Portfolio position information from broker."""
    symbol: str
    quantity: int
    average_price: Decimal
    current_price: Decimal
    market_value: Decimal
    unrealized_pnl: Decimal
    last_update: datetime

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary representation."""
        return {
            'symbol': self.symbol,
            'quantity': self.quantity,
            'average_price': float(self.average_price),
            'current_price': float(self.current_price),
            'market_value': float(self.market_value),
            'unrealized_pnl': float(self.unrealized_pnl),
            'last_update': self.last_update.isoformat()
        }


class BaseBroker(ABC):
    """
    Abstract base class for all broker implementations.

    Defines the standard interface that all brokers must implement,
    ensuring consistent behavior across different broker types.
    """

    def __init__(self, broker_name: str, config: Dict[str, Any]):
        """
        Initialize broker.

        Args:
            broker_name: Name/identifier for the broker
            config: Broker-specific configuration
        """
        self.broker_name = broker_name
        self.config = config
        self.connection_status = ConnectionStatus.DISCONNECTED
        self.last_connection_time = None
        self.last_error = None

        logger.info(f"Initializing {broker_name} broker")

    @abstractmethod
    def connect(self) -> bool:
        """
        Establish connection to the broker.

        Returns:
            bool: True if connection successful, False otherwise
        """
        pass

    @abstractmethod
    def disconnect(self) -> bool:
        """
        Disconnect from the broker.

        Returns:
            bool: True if disconnection successful, False otherwise
        """
        pass

    @abstractmethod
    def is_connected(self) -> bool:
        """
        Check if broker connection is active.

        Returns:
            bool: True if connected, False otherwise
        """
        pass

    @abstractmethod
    def place_order(self, order_data: Dict[str, Any]) -> OrderExecutionResult:
        """
        Place an order with the broker.

        Args:
            order_data: Order details including symbol, quantity, price, etc.

        Returns:
            OrderExecutionResult: Result of order placement attempt

        Raises:
            BrokerError: If order placement fails
        """
        pass

    @abstractmethod
    def cancel_order(self, broker_order_id: str) -> bool:
        """
        Cancel an existing order.

        Args:
            broker_order_id: Broker's order identifier

        Returns:
            bool: True if cancellation successful, False otherwise

        Raises:
            BrokerError: If cancellation fails
        """
        pass

    @abstractmethod
    def get_order_status(self, broker_order_id: str) -> OrderStatusResult:
        """
        Get current status of an order.

        Args:
            broker_order_id: Broker's order identifier

        Returns:
            OrderStatusResult: Current order status and details

        Raises:
            BrokerError: If status query fails
        """
        pass

    @abstractmethod
    def get_portfolio_positions(self) -> List[PortfolioPosition]:
        """
        Get current portfolio positions from broker.

        Returns:
            List[PortfolioPosition]: Current positions

        Raises:
            BrokerError: If portfolio query fails
        """
        pass

    @abstractmethod
    def get_cash_balance(self) -> Decimal:
        """
        Get available cash balance.

        Returns:
            Decimal: Available cash balance

        Raises:
            BrokerError: If balance query fails
        """
        pass

    @abstractmethod
    def get_account_summary(self) -> Dict[str, Any]:
        """
        Get comprehensive account summary.

        Returns:
            Dict: Account summary including balances, positions, etc.

        Raises:
            BrokerError: If account query fails
        """
        pass

    # Optional methods with default implementations

    def validate_order(self, order_data: Dict[str, Any]) -> tuple[bool, str]:
        """
        Validate order before placement (default implementation).

        Args:
            order_data: Order details to validate

        Returns:
            tuple[bool, str]: (is_valid, error_message)
        """
        # Basic validation - subclasses can override for broker-specific validation
        required_fields = ['symbol', 'side', 'quantity', 'order_type']

        for field in required_fields:
            if field not in order_data or order_data[field] is None:
                return False, f"Missing required field: {field}"

        if order_data['quantity'] <= 0:
            return False, "Quantity must be positive"

        if order_data['order_type'] == OrderType.LIMIT and 'price' not in order_data:
            return False, "Limit orders require a price"

        if order_data.get('price', 0) <= 0 and order_data['order_type'] == OrderType.LIMIT:
            return False, "Price must be positive for limit orders"

        return True, ""

    def get_connection_info(self) -> Dict[str, Any]:
        """
        Get connection status and information.

        Returns:
            Dict: Connection status and details
        """
        return {
            'broker_name': self.broker_name,
            'status': self.connection_status.value,
            'last_connection_time': self.last_connection_time.isoformat() if self.last_connection_time else None,
            'last_error': str(self.last_error) if self.last_error else None,
            'is_connected': self.is_connected()
        }

    def get_broker_info(self) -> Dict[str, Any]:
        """
        Get broker information and capabilities.

        Returns:
            Dict: Broker information
        """
        return {
            'broker_name': self.broker_name,
            'broker_type': self.__class__.__name__,
            'connection_status': self.connection_status.value,
            'supported_order_types': [ot.value for ot in OrderType],
            'config': {k: v for k, v in self.config.items() if k not in ['password', 'api_key', 'secret']}
        }

    def test_connection(self) -> Dict[str, Any]:
        """
        Test broker connection and basic functionality.

        Returns:
            Dict: Test results
        """
        test_results = {
            'connection_test': False,
            'balance_query_test': False,
            'portfolio_query_test': False,
            'errors': []
        }

        try:
            # Test connection
            if self.connect():
                test_results['connection_test'] = True

                # Test balance query
                try:
                    balance = self.get_cash_balance()
                    test_results['balance_query_test'] = True
                except Exception as e:
                    test_results['errors'].append(f"Balance query failed: {str(e)}")

                # Test portfolio query
                try:
                    positions = self.get_portfolio_positions()
                    test_results['portfolio_query_test'] = True
                except Exception as e:
                    test_results['errors'].append(f"Portfolio query failed: {str(e)}")

            else:
                test_results['errors'].append("Connection failed")

        except Exception as e:
            test_results['errors'].append(f"Connection test failed: {str(e)}")

        return test_results

    def _update_connection_status(self, status: ConnectionStatus, error: Optional[Exception] = None) -> None:
        """
        Update connection status (internal method).

        Args:
            status: New connection status
            error: Optional error if status change due to error
        """
        old_status = self.connection_status
        self.connection_status = status

        if status == ConnectionStatus.CONNECTED:
            self.last_connection_time = datetime.utcnow()
            self.last_error = None
        elif error:
            self.last_error = error

        if old_status != status:
            logger.info(f"Broker {self.broker_name} status changed: {old_status.value} -> {status.value}")

    def _create_order_execution_result(
        self,
        success: bool,
        message: str,
        broker_order_id: Optional[str] = None,
        status: Optional[OrderStatus] = None,
        details: Optional[Dict[str, Any]] = None
    ) -> OrderExecutionResult:
        """
        Create standardized order execution result.

        Args:
            success: Whether execution was successful
            message: Result message
            broker_order_id: Broker's order ID (if successful)
            status: Order status
            details: Additional details

        Returns:
            OrderExecutionResult: Standardized result object
        """
        return OrderExecutionResult(
            success=success,
            broker_order_id=broker_order_id,
            status=status or (OrderStatus.SUBMITTED if success else OrderStatus.REJECTED),
            message=message,
            timestamp=datetime.utcnow(),
            details=details or {}
        )

    def _create_order_status_result(
        self,
        status: OrderStatus,
        filled_quantity: int = 0,
        filled_price: Optional[Decimal] = None,
        remaining_quantity: Optional[int] = None,
        average_price: Optional[Decimal] = None,
        reason: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None
    ) -> OrderStatusResult:
        """
        Create standardized order status result.

        Args:
            status: Current order status
            filled_quantity: Quantity filled
            filled_price: Price of last fill
            remaining_quantity: Remaining unfilled quantity
            average_price: Average fill price
            reason: Status reason (for rejections/cancellations)
            details: Additional details

        Returns:
            OrderStatusResult: Standardized status result
        """
        return OrderStatusResult(
            status=status,
            filled_quantity=filled_quantity,
            filled_price=filled_price,
            remaining_quantity=remaining_quantity or 0,
            average_price=average_price,
            last_update=datetime.utcnow(),
            reason=reason,
            details=details or {}
        )