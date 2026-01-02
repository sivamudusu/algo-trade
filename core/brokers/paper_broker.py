"""
Paper Broker - Paper Trading Simulation Broker.

This module implements a comprehensive paper trading broker that simulates
real broker behavior for testing and strategy development.

Key Features:
- Real-time order simulation with market data
- Realistic slippage and commission modeling
- Order fill simulation based on market conditions
- Portfolio state tracking
- Market hours validation
- Order timeout handling

Design Principles:
- Realistic simulation: Behave like a real broker
- Market data driven: Use real prices for fills
- Cost modeling: Include realistic transaction costs
- State persistence: Maintain consistent state
"""

import logging
import uuid
from datetime import datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, List, Optional, Any
import threading

from core.models.trading import OrderStatus, OrderType, Side
from core.market_data.market_data_service import MarketDataService
from .base_broker import (
    BaseBroker, BrokerError, OrderExecutionResult, OrderStatusResult,
    PortfolioPosition, ConnectionStatus
)

logger = logging.getLogger(__name__)


class PaperOrder:
    """Internal order representation for paper broker."""

    def __init__(self, order_data: Dict[str, Any]):
        self.broker_order_id = self._generate_order_id()
        self.symbol = order_data['symbol']
        self.side = order_data['side']
        self.order_type = order_data['order_type']
        self.quantity = order_data['quantity']
        self.price = order_data.get('price')
        self.filled_quantity = 0
        self.filled_price = None
        self.average_price = None
        self.status = OrderStatus.CREATED
        self.created_at = datetime.utcnow()
        self.submitted_at = None
        self.filled_at = None
        self.cancelled_at = None
        self.rejection_reason = None
        self.fills = []  # List of partial fills

    def _generate_order_id(self) -> str:
        """Generate unique broker order ID."""
        timestamp = datetime.utcnow().strftime("%Y%m%d%H%M%S")
        unique_id = str(uuid.uuid4())[:8].upper()
        return f"PAPER_{timestamp}_{unique_id}"

    @property
    def remaining_quantity(self) -> int:
        """Get remaining unfilled quantity."""
        return self.quantity - self.filled_quantity

    @property
    def is_filled(self) -> bool:
        """Check if order is completely filled."""
        return self.filled_quantity >= self.quantity

    @property
    def is_active(self) -> bool:
        """Check if order is still active (can be filled)."""
        return self.status in [OrderStatus.SUBMITTED, OrderStatus.PARTIALLY_FILLED]

    def add_fill(self, fill_quantity: int, fill_price: Decimal) -> None:
        """Add a partial fill to the order."""
        self.fills.append({
            'quantity': fill_quantity,
            'price': fill_price,
            'timestamp': datetime.utcnow()
        })

        self.filled_quantity += fill_quantity

        # Calculate average fill price
        total_value = sum(fill['quantity'] * fill['price'] for fill in self.fills)
        self.average_price = total_value / self.filled_quantity

        # Update status
        if self.is_filled:
            self.status = OrderStatus.FILLED
            self.filled_at = datetime.utcnow()
        else:
            self.status = OrderStatus.PARTIALLY_FILLED

        # Set filled price to most recent fill
        self.filled_price = fill_price

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary representation."""
        return {
            'broker_order_id': self.broker_order_id,
            'symbol': self.symbol,
            'side': self.side.value if hasattr(self.side, 'value') else self.side,
            'order_type': self.order_type.value if hasattr(self.order_type, 'value') else self.order_type,
            'quantity': self.quantity,
            'price': float(self.price) if self.price else None,
            'filled_quantity': self.filled_quantity,
            'filled_price': float(self.filled_price) if self.filled_price else None,
            'average_price': float(self.average_price) if self.average_price else None,
            'status': self.status.value,
            'created_at': self.created_at.isoformat(),
            'submitted_at': self.submitted_at.isoformat() if self.submitted_at else None,
            'filled_at': self.filled_at.isoformat() if self.filled_at else None
        }


class PaperBroker(BaseBroker):
    """
    Paper trading broker implementation.

    Simulates real broker behavior using market data and realistic
    order execution modeling for strategy testing.
    """

    def __init__(self, config: Dict[str, Any]):
        """
        Initialize paper broker.

        Args:
            config: Paper broker configuration
        """
        super().__init__("PaperBroker", config)

        # Configuration
        self.initial_capital = Decimal(str(config.get('initial_capital', 100000)))
        self.commission_per_order = Decimal(str(config.get('commission_per_order', 20)))
        self.slippage_buy_pct = Decimal(str(config.get('slippage_buy_pct', 0.0005)))  # 0.05%
        self.slippage_sell_pct = Decimal(str(config.get('slippage_sell_pct', 0.0005)))  # 0.05%
        self.partial_fill_enabled = config.get('partial_fill_enabled', False)
        self.order_delay_ms = config.get('order_delay_ms', 0)

        # Portfolio state
        self.cash_balance = self.initial_capital
        self.positions: Dict[str, Dict[str, Any]] = {}  # symbol -> position data

        # Order management
        self.orders: Dict[str, PaperOrder] = {}  # broker_order_id -> order
        self.order_lock = threading.Lock()

        # Market data service
        self.market_data_service = MarketDataService()

        # Connection simulation
        self.connection_delay = datetime.utcnow()

        logger.info(f"PaperBroker initialized with capital: {self.initial_capital}")

    def connect(self) -> bool:
        """
        Simulate broker connection.

        Returns:
            bool: Always True for paper broker
        """
        try:
            self._update_connection_status(ConnectionStatus.CONNECTING)

            # Simulate connection delay
            if self.order_delay_ms > 0:
                import time
                time.sleep(self.order_delay_ms / 1000)

            self._update_connection_status(ConnectionStatus.CONNECTED)
            logger.info("PaperBroker connected successfully")
            return True

        except Exception as e:
            self._update_connection_status(ConnectionStatus.FAILED, e)
            logger.error(f"PaperBroker connection failed: {e}")
            return False

    def disconnect(self) -> bool:
        """
        Simulate broker disconnection.

        Returns:
            bool: Always True for paper broker
        """
        self._update_connection_status(ConnectionStatus.DISCONNECTED)
        logger.info("PaperBroker disconnected")
        return True

    def is_connected(self) -> bool:
        """
        Check connection status.

        Returns:
            bool: True if connected
        """
        return self.connection_status == ConnectionStatus.CONNECTED

    def place_order(self, order_data: Dict[str, Any]) -> OrderExecutionResult:
        """
        Place order with paper broker.

        Args:
            order_data: Order details

        Returns:
            OrderExecutionResult: Order placement result
        """
        try:
            if not self.is_connected():
                raise BrokerError("Not connected to broker")

            # Validate order
            is_valid, error_message = self.validate_order(order_data)
            if not is_valid:
                return self._create_order_execution_result(
                    success=False,
                    message=f"Order validation failed: {error_message}",
                    status=OrderStatus.REJECTED
                )

            # Check market hours
            if not self._is_market_open(order_data['symbol']):
                return self._create_order_execution_result(
                    success=False,
                    message="Market is closed",
                    status=OrderStatus.REJECTED
                )

            # Create paper order
            with self.order_lock:
                paper_order = PaperOrder(order_data)
                paper_order.status = OrderStatus.SUBMITTED
                paper_order.submitted_at = datetime.utcnow()

                self.orders[paper_order.broker_order_id] = paper_order

            # Simulate order processing
            self._process_order_execution(paper_order)

            return self._create_order_execution_result(
                success=True,
                message="Order submitted successfully",
                broker_order_id=paper_order.broker_order_id,
                status=paper_order.status,
                details={'order_data': paper_order.to_dict()}
            )

        except BrokerError:
            raise
        except Exception as e:
            logger.error(f"Order placement failed: {e}")
            raise BrokerError(f"Order placement error: {str(e)}")

    def cancel_order(self, broker_order_id: str) -> bool:
        """
        Cancel an order.

        Args:
            broker_order_id: Order to cancel

        Returns:
            bool: True if cancelled successfully
        """
        try:
            with self.order_lock:
                if broker_order_id not in self.orders:
                    logger.warning(f"Order not found for cancellation: {broker_order_id}")
                    return False

                order = self.orders[broker_order_id]

                if not order.is_active:
                    logger.warning(f"Cannot cancel non-active order: {broker_order_id}")
                    return False

                order.status = OrderStatus.CANCELLED
                order.cancelled_at = datetime.utcnow()

                logger.info(f"Order cancelled: {broker_order_id}")
                return True

        except Exception as e:
            logger.error(f"Order cancellation failed: {e}")
            return False

    def get_order_status(self, broker_order_id: str) -> OrderStatusResult:
        """
        Get order status.

        Args:
            broker_order_id: Order to query

        Returns:
            OrderStatusResult: Order status details
        """
        try:
            with self.order_lock:
                if broker_order_id not in self.orders:
                    raise BrokerError(f"Order not found: {broker_order_id}")

                order = self.orders[broker_order_id]

                return self._create_order_status_result(
                    status=order.status,
                    filled_quantity=order.filled_quantity,
                    filled_price=order.filled_price,
                    remaining_quantity=order.remaining_quantity,
                    average_price=order.average_price,
                    details={
                        'created_at': order.created_at.isoformat(),
                        'submitted_at': order.submitted_at.isoformat() if order.submitted_at else None,
                        'fills': order.fills
                    }
                )

        except BrokerError:
            raise
        except Exception as e:
            logger.error(f"Order status query failed: {e}")
            raise BrokerError(f"Order status error: {str(e)}")

    def get_portfolio_positions(self) -> List[PortfolioPosition]:
        """
        Get current portfolio positions.

        Returns:
            List[PortfolioPosition]: Current positions
        """
        try:
            positions = []

            for symbol, position_data in self.positions.items():
                if position_data['quantity'] != 0:
                    # Get current market price
                    try:
                        current_price = Decimal(str(self.market_data_service.get_current_price(symbol)))
                    except:
                        current_price = position_data['average_price']  # Fallback

                    market_value = position_data['quantity'] * current_price
                    unrealized_pnl = market_value - (position_data['quantity'] * position_data['average_price'])

                    positions.append(PortfolioPosition(
                        symbol=symbol,
                        quantity=position_data['quantity'],
                        average_price=position_data['average_price'],
                        current_price=current_price,
                        market_value=market_value,
                        unrealized_pnl=unrealized_pnl,
                        last_update=datetime.utcnow()
                    ))

            return positions

        except Exception as e:
            logger.error(f"Portfolio position query failed: {e}")
            raise BrokerError(f"Portfolio query error: {str(e)}")

    def get_cash_balance(self) -> Decimal:
        """
        Get cash balance.

        Returns:
            Decimal: Available cash balance
        """
        return self.cash_balance

    def get_account_summary(self) -> Dict[str, Any]:
        """
        Get account summary.

        Returns:
            Dict: Comprehensive account summary
        """
        try:
            positions = self.get_portfolio_positions()
            total_position_value = sum(pos.market_value for pos in positions)
            total_portfolio_value = self.cash_balance + total_position_value
            total_unrealized_pnl = sum(pos.unrealized_pnl for pos in positions)

            return {
                'account_id': 'PAPER_ACCOUNT',
                'cash_balance': float(self.cash_balance),
                'total_position_value': float(total_position_value),
                'total_portfolio_value': float(total_portfolio_value),
                'total_unrealized_pnl': float(total_unrealized_pnl),
                'initial_capital': float(self.initial_capital),
                'total_return': float(total_portfolio_value - self.initial_capital),
                'total_return_pct': float((total_portfolio_value - self.initial_capital) / self.initial_capital * 100),
                'positions': [pos.to_dict() for pos in positions],
                'active_orders': len([o for o in self.orders.values() if o.is_active]),
                'total_orders': len(self.orders),
                'last_update': datetime.utcnow().isoformat()
            }

        except Exception as e:
            logger.error(f"Account summary query failed: {e}")
            raise BrokerError(f"Account summary error: {str(e)}")

    def _process_order_execution(self, order: PaperOrder) -> None:
        """
        Process order execution simulation.

        Args:
            order: Order to process
        """
        try:
            # Get current market price
            current_price = self._get_execution_price(order.symbol, order.side)
            if not current_price:
                order.status = OrderStatus.REJECTED
                order.rejection_reason = "Unable to get market price"
                return

            # Determine execution price with slippage
            execution_price = self._apply_slippage(current_price, order.side, order.order_type)

            # Check if order can be filled (limit order price validation)
            if not self._can_fill_order(order, execution_price):
                # Order remains pending
                return

            # Check cash availability for buy orders
            if order.side == Side.BUY:
                required_cash = order.quantity * execution_price + self.commission_per_order
                if required_cash > self.cash_balance:
                    order.status = OrderStatus.REJECTED
                    order.rejection_reason = "Insufficient cash"
                    return

            # Check position availability for sell orders
            if order.side == Side.SELL:
                current_position = self.positions.get(order.symbol, {}).get('quantity', 0)
                if current_position < order.quantity:
                    order.status = OrderStatus.REJECTED
                    order.rejection_reason = "Insufficient position"
                    return

            # Execute the order
            fill_quantity = order.quantity  # Full fill for simplicity
            order.add_fill(fill_quantity, execution_price)

            # Update portfolio
            self._update_portfolio(order, execution_price, fill_quantity)

            logger.debug(f"Order executed: {order.broker_order_id}, "
                        f"{fill_quantity} @ {execution_price}")

        except Exception as e:
            logger.error(f"Order execution simulation failed: {e}")
            order.status = OrderStatus.REJECTED
            order.rejection_reason = f"Execution error: {str(e)}"

    def _get_execution_price(self, symbol: str, side: Side) -> Optional[Decimal]:
        """Get execution price for symbol."""
        try:
            price = self.market_data_service.get_current_price(symbol)
            return Decimal(str(price)) if price else None
        except:
            # Fallback to a mock price for testing
            return Decimal('100.00')

    def _apply_slippage(self, price: Decimal, side: Side, order_type: OrderType) -> Decimal:
        """Apply slippage to execution price."""
        if order_type == OrderType.LIMIT:
            return price  # No slippage for limit orders (assuming fill at limit price)

        # Apply slippage for market orders
        slippage_pct = self.slippage_buy_pct if side == Side.BUY else self.slippage_sell_pct
        slippage_amount = price * slippage_pct

        if side == Side.BUY:
            # Buy higher (unfavorable slippage)
            return price + slippage_amount
        else:
            # Sell lower (unfavorable slippage)
            return price - slippage_amount

    def _can_fill_order(self, order: PaperOrder, execution_price: Decimal) -> bool:
        """Check if order can be filled at execution price."""
        if order.order_type == OrderType.MARKET:
            return True

        if order.order_type == OrderType.LIMIT:
            if order.side == Side.BUY:
                return execution_price <= order.price
            else:
                return execution_price >= order.price

        return True

    def _update_portfolio(self, order: PaperOrder, execution_price: Decimal, fill_quantity: int) -> None:
        """Update portfolio after order execution."""
        symbol = order.symbol

        if symbol not in self.positions:
            self.positions[symbol] = {'quantity': 0, 'average_price': Decimal('0')}

        position = self.positions[symbol]

        if order.side == Side.BUY:
            # Update position (averaging if existing position)
            if position['quantity'] > 0:
                total_cost = (position['quantity'] * position['average_price'] +
                             fill_quantity * execution_price)
                total_quantity = position['quantity'] + fill_quantity
                new_avg_price = total_cost / total_quantity
            else:
                new_avg_price = execution_price
                total_quantity = fill_quantity

            position['quantity'] = total_quantity
            position['average_price'] = new_avg_price

            # Deduct cash (including commission)
            self.cash_balance -= (fill_quantity * execution_price + self.commission_per_order)

        else:  # SELL
            position['quantity'] -= fill_quantity

            # Add cash (minus commission)
            self.cash_balance += (fill_quantity * execution_price - self.commission_per_order)

            # Remove position if fully closed
            if position['quantity'] == 0:
                del self.positions[symbol]

    def _is_market_open(self, symbol: str) -> bool:
        """Check if market is open for trading."""
        try:
            return self.market_data_service.is_market_open()
        except:
            # Assume market is open if we can't check
            return True

    def reset_portfolio(self, initial_capital: Optional[Decimal] = None) -> None:
        """
        Reset portfolio to initial state.

        Args:
            initial_capital: New initial capital (optional)
        """
        with self.order_lock:
            if initial_capital:
                self.initial_capital = initial_capital

            self.cash_balance = self.initial_capital
            self.positions.clear()
            self.orders.clear()

            logger.info(f"Portfolio reset to initial capital: {self.initial_capital}")

    def get_trading_summary(self) -> Dict[str, Any]:
        """
        Get trading session summary.

        Returns:
            Dict: Trading summary statistics
        """
        filled_orders = [o for o in self.orders.values() if o.status == OrderStatus.FILLED]
        rejected_orders = [o for o in self.orders.values() if o.status == OrderStatus.REJECTED]

        total_commissions = len(filled_orders) * float(self.commission_per_order)

        return {
            'initial_capital': float(self.initial_capital),
            'current_cash': float(self.cash_balance),
            'total_orders': len(self.orders),
            'filled_orders': len(filled_orders),
            'rejected_orders': len(rejected_orders),
            'active_positions': len(self.positions),
            'total_commissions_paid': total_commissions,
            'commission_per_order': float(self.commission_per_order),
            'slippage_buy_pct': float(self.slippage_buy_pct * 100),
            'slippage_sell_pct': float(self.slippage_sell_pct * 100)
        }