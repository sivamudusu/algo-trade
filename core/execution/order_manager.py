"""
Order Manager - Order Lifecycle and State Tracking.

This module manages the complete lifecycle of orders from creation to completion:
- Order ID generation and tracking
- Order state machine management
- Pending order queue management
- Order timeout handling
- Order-to-position mapping

Key Features:
- Unique client order ID generation
- Thread-safe order tracking
- Order timeout monitoring
- Order state validation
- Integration with database persistence

Design Principles:
- State consistency: Orders always have valid states
- Timeout handling: Automatic cleanup of stale orders
- Thread safety: Safe for concurrent access
- Audit trail: Complete order lifecycle tracking
"""

import logging
import uuid
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Set
from threading import RLock
from collections import defaultdict

from core.models.trading import Order, OrderStatus

logger = logging.getLogger(__name__)


class OrderManager:
    """
    Comprehensive order lifecycle management.

    Handles order creation, tracking, state transitions, and cleanup
    for both paper and live trading environments.
    """

    def __init__(self):
        """Initialize order manager."""
        self._orders: Dict[str, Order] = {}  # client_order_id -> Order
        self._broker_order_mapping: Dict[str, str] = {}  # broker_order_id -> client_order_id
        self._pending_orders: Set[str] = set()  # client_order_ids of pending orders
        self._completed_orders: Set[str] = set()  # client_order_ids of completed orders

        # Order timeouts
        self._order_timeouts: Dict[str, datetime] = {}  # client_order_id -> timeout_time

        # Statistics tracking
        self._order_statistics = {
            'total_orders': 0,
            'completed_orders': 0,
            'rejected_orders': 0,
            'timed_out_orders': 0
        }

        # Thread safety
        self._lock = RLock()

        logger.info("OrderManager initialized")

    def generate_client_order_id(self) -> str:
        """
        Generate unique client order ID.

        Returns:
            str: Unique order identifier
        """
        # Format: ORD_YYYYMMDD_HHMMSS_UUID4
        timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        unique_id = str(uuid.uuid4())[:8].upper()
        return f"ORD_{timestamp}_{unique_id}"

    def register_order(self, order: Order, timeout_seconds: int = 300) -> None:
        """
        Register a new order for tracking.

        Args:
            order: Order to register
            timeout_seconds: Timeout for order (default 5 minutes)
        """
        with self._lock:
            client_order_id = order.client_order_id

            # Validate order
            if client_order_id in self._orders:
                logger.warning(f"Order {client_order_id} already exists")
                return

            # Register order
            self._orders[client_order_id] = order
            self._pending_orders.add(client_order_id)

            # Set timeout
            timeout_time = datetime.utcnow() + timedelta(seconds=timeout_seconds)
            self._order_timeouts[client_order_id] = timeout_time

            # Update statistics
            self._order_statistics['total_orders'] += 1

            logger.debug(f"Order registered: {client_order_id}")

    def update_broker_order_id(self, client_order_id: str, broker_order_id: str) -> None:
        """
        Update order with broker order ID.

        Args:
            client_order_id: Internal order ID
            broker_order_id: Broker's order ID
        """
        with self._lock:
            if client_order_id not in self._orders:
                logger.error(f"Cannot update unknown order: {client_order_id}")
                return

            # Update mapping
            self._broker_order_mapping[broker_order_id] = client_order_id

            # Update order
            order = self._orders[client_order_id]
            order.broker_order_id = broker_order_id

            logger.debug(f"Broker order ID updated: {client_order_id} -> {broker_order_id}")

    def get_order(self, client_order_id: str) -> Optional[Order]:
        """
        Get order by client order ID.

        Args:
            client_order_id: Internal order ID

        Returns:
            Order: Order object or None if not found
        """
        with self._lock:
            return self._orders.get(client_order_id)

    def get_order_by_broker_id(self, broker_order_id: str) -> Optional[Order]:
        """
        Get order by broker order ID.

        Args:
            broker_order_id: Broker's order ID

        Returns:
            Order: Order object or None if not found
        """
        with self._lock:
            client_order_id = self._broker_order_mapping.get(broker_order_id)
            if client_order_id:
                return self._orders.get(client_order_id)
            return None

    def get_pending_orders(self) -> List[Order]:
        """
        Get all pending orders.

        Returns:
            List[Order]: List of pending orders
        """
        with self._lock:
            return [
                self._orders[order_id]
                for order_id in self._pending_orders
                if order_id in self._orders
            ]

    def get_completed_orders(self) -> List[Order]:
        """
        Get all completed orders.

        Returns:
            List[Order]: List of completed orders
        """
        with self._lock:
            return [
                self._orders[order_id]
                for order_id in self._completed_orders
                if order_id in self._orders
            ]

    def complete_order(self, client_order_id: str) -> None:
        """
        Mark order as completed.

        Args:
            client_order_id: Order to complete
        """
        with self._lock:
            if client_order_id not in self._orders:
                logger.warning(f"Cannot complete unknown order: {client_order_id}")
                return

            # Move from pending to completed
            if client_order_id in self._pending_orders:
                self._pending_orders.remove(client_order_id)
                self._completed_orders.add(client_order_id)

                # Remove timeout
                self._order_timeouts.pop(client_order_id, None)

                # Update statistics
                order = self._orders[client_order_id]
                if order.status == OrderStatus.FILLED:
                    self._order_statistics['completed_orders'] += 1
                elif order.status in [OrderStatus.REJECTED, OrderStatus.CANCELLED]:
                    self._order_statistics['rejected_orders'] += 1

                logger.debug(f"Order completed: {client_order_id}")

    def cancel_order(self, client_order_id: str) -> bool:
        """
        Mark order as cancelled.

        Args:
            client_order_id: Order to cancel

        Returns:
            bool: True if order was pending and cancelled
        """
        with self._lock:
            if client_order_id not in self._orders:
                logger.warning(f"Cannot cancel unknown order: {client_order_id}")
                return False

            if client_order_id not in self._pending_orders:
                logger.warning(f"Cannot cancel non-pending order: {client_order_id}")
                return False

            # Update order status
            order = self._orders[client_order_id]
            order.status = OrderStatus.CANCELLED
            order.execution_reason = "Cancelled by system"

            # Complete the order
            self.complete_order(client_order_id)

            logger.info(f"Order cancelled: {client_order_id}")
            return True

    def cancel_all_pending_orders(self) -> int:
        """
        Cancel all pending orders.

        Returns:
            int: Number of orders cancelled
        """
        with self._lock:
            pending_order_ids = list(self._pending_orders)
            cancelled_count = 0

            for client_order_id in pending_order_ids:
                if self.cancel_order(client_order_id):
                    cancelled_count += 1

            logger.info(f"Cancelled {cancelled_count} pending orders")
            return cancelled_count

    def check_timeouts(self) -> List[str]:
        """
        Check for timed-out orders and mark them as expired.

        Returns:
            List[str]: List of timed-out order IDs
        """
        with self._lock:
            current_time = datetime.utcnow()
            timed_out_orders = []

            for client_order_id, timeout_time in list(self._order_timeouts.items()):
                if current_time > timeout_time:
                    # Mark order as timed out
                    if client_order_id in self._orders:
                        order = self._orders[client_order_id]
                        order.status = OrderStatus.CANCELLED
                        order.execution_reason = "Order timeout"

                        # Complete the order
                        self.complete_order(client_order_id)
                        timed_out_orders.append(client_order_id)

                        # Update statistics
                        self._order_statistics['timed_out_orders'] += 1

            if timed_out_orders:
                logger.warning(f"Orders timed out: {timed_out_orders}")

            return timed_out_orders

    def get_orders_by_symbol(self, symbol: str) -> List[Order]:
        """
        Get all orders for a specific symbol.

        Args:
            symbol: Trading symbol

        Returns:
            List[Order]: Orders for the symbol
        """
        with self._lock:
            return [
                order for order in self._orders.values()
                if order.symbol == symbol
            ]

    def get_orders_by_status(self, status: OrderStatus) -> List[Order]:
        """
        Get all orders with specific status.

        Args:
            status: Order status to filter by

        Returns:
            List[Order]: Orders with the specified status
        """
        with self._lock:
            return [
                order for order in self._orders.values()
                if order.status == status
            ]

    def get_order_count_by_status(self) -> Dict[str, int]:
        """
        Get count of orders by status.

        Returns:
            Dict[str, int]: Order counts by status
        """
        with self._lock:
            status_counts = defaultdict(int)
            for order in self._orders.values():
                status_counts[order.status.value] += 1
            return dict(status_counts)

    def get_statistics(self) -> Dict[str, int]:
        """
        Get order manager statistics.

        Returns:
            Dict[str, int]: Statistics summary
        """
        with self._lock:
            return {
                **self._order_statistics,
                'pending_orders': len(self._pending_orders),
                'total_tracked': len(self._orders)
            }

    def validate_order_state(self, client_order_id: str) -> Dict[str, bool]:
        """
        Validate order state consistency.

        Args:
            client_order_id: Order to validate

        Returns:
            Dict[str, bool]: Validation results
        """
        with self._lock:
            if client_order_id not in self._orders:
                return {'exists': False}

            order = self._orders[client_order_id]
            results = {'exists': True}

            # Check if pending status matches tracking
            is_tracked_as_pending = client_order_id in self._pending_orders
            is_status_pending = order.status in [
                OrderStatus.CREATED, OrderStatus.RISK_APPROVED,
                OrderStatus.SUBMITTED, OrderStatus.PARTIALLY_FILLED
            ]

            results['status_consistent'] = is_tracked_as_pending == is_status_pending

            # Check broker ID mapping
            if order.broker_order_id:
                mapped_client_id = self._broker_order_mapping.get(order.broker_order_id)
                results['broker_mapping_consistent'] = mapped_client_id == client_order_id
            else:
                results['broker_mapping_consistent'] = True

            # Check timeout consistency
            has_timeout = client_order_id in self._order_timeouts
            should_have_timeout = is_tracked_as_pending
            results['timeout_consistent'] = has_timeout == should_have_timeout

            return results

    def cleanup_completed_orders(self, max_age_hours: int = 24) -> int:
        """
        Clean up old completed orders from memory.

        Args:
            max_age_hours: Maximum age to keep completed orders

        Returns:
            int: Number of orders cleaned up
        """
        with self._lock:
            cutoff_time = datetime.utcnow() - timedelta(hours=max_age_hours)
            cleaned_count = 0

            completed_order_ids = list(self._completed_orders)

            for client_order_id in completed_order_ids:
                order = self._orders.get(client_order_id)
                if order and order.created_at and order.created_at < cutoff_time:
                    # Remove from tracking
                    del self._orders[client_order_id]
                    self._completed_orders.remove(client_order_id)

                    # Remove broker mapping if exists
                    if order.broker_order_id:
                        self._broker_order_mapping.pop(order.broker_order_id, None)

                    cleaned_count += 1

            if cleaned_count > 0:
                logger.info(f"Cleaned up {cleaned_count} old completed orders")

            return cleaned_count

    def reset_for_new_session(self) -> None:
        """Reset order manager for a new trading session."""
        with self._lock:
            # Cancel all pending orders first
            self.cancel_all_pending_orders()

            # Clear all tracking
            self._orders.clear()
            self._broker_order_mapping.clear()
            self._pending_orders.clear()
            self._completed_orders.clear()
            self._order_timeouts.clear()

            # Reset statistics
            self._order_statistics = {
                'total_orders': 0,
                'completed_orders': 0,
                'rejected_orders': 0,
                'timed_out_orders': 0
            }

            logger.info("OrderManager reset for new session")

    def get_session_summary(self) -> Dict[str, any]:
        """
        Get summary of current session.

        Returns:
            Dict: Session summary
        """
        with self._lock:
            return {
                'statistics': self.get_statistics(),
                'status_breakdown': self.get_order_count_by_status(),
                'pending_order_count': len(self._pending_orders),
                'completed_order_count': len(self._completed_orders),
                'total_orders': len(self._orders)
            }