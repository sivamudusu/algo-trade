"""
Execution Engine - Main Orchestrator for Real-time Trading.

This module provides the main execution engine that coordinates all aspects of
real-time trading including signal processing, order execution, portfolio
management, and risk compliance.

Key Features:
- Signal-to-order conversion with risk validation
- Real-time order fill monitoring
- Position and stop-loss management
- Integration with broker APIs (paper and live)
- Comprehensive error handling and recovery
- State persistence for reliability

Design Principles:
- Risk-first: No order placement without risk approval
- State integrity: All states persisted to database
- Real-time: Process market data updates immediately
- Fault-tolerant: Handle broker disconnections gracefully
"""

import logging
import time
from datetime import datetime, date
from decimal import Decimal
from typing import Dict, List, Optional, Any, Union
from enum import Enum

from sqlalchemy.exc import SQLAlchemyError

from core.models.market_data import MarketData
from core.models.trading import Order, Position, OrderStatus, OrderType, Side
from core.database import db_manager
from .order_manager import OrderManager
from .portfolio_manager import PortfolioManager
from .execution_state import ExecutionState

logger = logging.getLogger(__name__)


class ExecutionMode(Enum):
    """Execution mode enumeration."""
    PAPER = "paper"
    LIVE = "live"


class ExecutionEngine:
    """
    Main execution engine for real-time trading operations.

    Coordinates signal processing, order execution, position management,
    and risk compliance across paper and live trading modes.
    """

    def __init__(
        self,
        broker,
        risk_manager,
        market_data_service,
        mode: ExecutionMode = ExecutionMode.PAPER
    ):
        """
        Initialize execution engine.

        Args:
            broker: Broker implementation (PaperBroker or LiveBroker)
            risk_manager: Risk manager instance
            market_data_service: Market data service for real-time prices
            mode: Execution mode (paper or live)
        """
        self.broker = broker
        self.risk_manager = risk_manager
        self.market_data_service = market_data_service
        self.mode = mode

        # Core components
        self.order_manager = OrderManager()
        self.portfolio_manager = PortfolioManager()
        self.state = ExecutionState()

        # State tracking
        self.is_trading_active = False
        self.current_trading_day = None
        self.last_market_update = None

        # Configuration
        self.config = {
            'order_timeout_seconds': 300,
            'fill_check_interval_ms': 100,
            'max_order_retries': 3,
            'market_hours_buffer_seconds': 60,
            'partial_fill_enabled': False
        }

        logger.info(f"ExecutionEngine initialized in {mode.value} mode")

    def start_trading_session(self, trading_date: date, initial_capital: Decimal) -> bool:
        """
        Start a new trading session.

        Args:
            trading_date: Date for the trading session
            initial_capital: Starting capital for the session

        Returns:
            bool: True if session started successfully
        """
        try:
            logger.info(f"Starting trading session for {trading_date} with capital {initial_capital}")

            # Check if broker is connected
            if not self.broker.is_connected():
                if not self.broker.connect():
                    logger.error("Failed to connect to broker")
                    return False

            # Initialize risk manager for the trading day
            self.risk_manager.start_trading_day(initial_capital)

            # Initialize portfolio manager
            self.portfolio_manager.initialize(initial_capital)

            # Initialize execution state
            self.state.initialize(initial_capital, trading_date)

            # Set current trading day
            self.current_trading_day = trading_date
            self.is_trading_active = True

            logger.info(f"Trading session started successfully for {trading_date}")
            return True

        except Exception as e:
            logger.error(f"Failed to start trading session: {e}")
            return False

    def stop_trading_session(self) -> Dict[str, Any]:
        """
        Stop the current trading session.

        Returns:
            Dict: Session summary and final state
        """
        try:
            logger.info("Stopping trading session")

            # Close all open positions if configured
            if self.portfolio_manager.has_open_position():
                logger.warning("Trading session ending with open positions")
                # Could implement forced position closing here

            # Cancel any pending orders
            self.order_manager.cancel_all_pending_orders()

            # End risk manager session
            self.risk_manager.end_trading_day()

            # Get final state
            final_state = self.state.get_final_session_state()

            # Mark session as inactive
            self.is_trading_active = False

            logger.info("Trading session stopped successfully")
            return final_state

        except Exception as e:
            logger.error(f"Error stopping trading session: {e}")
            return {'error': str(e)}

    def process_signal(self, signal: Dict, market_data: MarketData) -> Dict[str, Any]:
        """
        Process a trading signal from the strategy engine.

        Args:
            signal: Trading signal from strategy
            market_data: Current market data

        Returns:
            Dict: Processing result with order details or rejection reason
        """
        if not self.is_trading_active:
            return {'success': False, 'reason': 'Trading session not active'}

        if self.risk_manager.kill_switch_active:
            return {'success': False, 'reason': 'Kill switch active - trading halted'}

        try:
            logger.debug(f"Processing signal: {signal}")

            # Validate signal structure
            if not self._validate_signal(signal):
                return {'success': False, 'reason': 'Invalid signal structure'}

            # Check market conditions
            if not self._validate_market_conditions(market_data):
                return {'success': False, 'reason': 'Invalid market conditions'}

            # Determine order type and parameters
            order_params = self._signal_to_order_params(signal, market_data)

            # Risk validation - CRITICAL STEP
            approved, reason, risk_data = self.risk_manager.validate_new_trade(
                entry_price=order_params['price'],
                quantity=order_params['quantity'],
                stop_loss_price=order_params.get('stop_loss_price'),
                symbol=order_params['symbol']
            )

            if not approved:
                logger.warning(f"Trade rejected by risk manager: {reason}")
                return {
                    'success': False,
                    'reason': f'Risk rejection: {reason}',
                    'risk_data': risk_data
                }

            # Create and submit order
            order = self._create_order(order_params, signal, risk_data)
            order.risk_approved = True
            order.risk_approval_reason = "Passed all risk checks"

            # Place order with broker
            broker_result = self.broker.place_order(order.to_dict())

            if broker_result['success']:
                # Update order with broker details
                order.broker_order_id = broker_result['broker_order_id']
                order.status = OrderStatus.SUBMITTED
                order.submitted_at = datetime.utcnow()

                # Register with order manager
                self.order_manager.register_order(order)

                # Save to database
                self._save_order_to_db(order)

                # Update execution state
                self.state.record_order_submitted(order)

                logger.info(f"Order submitted successfully: {order.client_order_id}")

                return {
                    'success': True,
                    'order_id': order.client_order_id,
                    'broker_order_id': order.broker_order_id,
                    'order_details': order.to_dict()
                }
            else:
                logger.error(f"Broker rejected order: {broker_result.get('reason', 'Unknown')}")
                return {
                    'success': False,
                    'reason': f"Broker rejection: {broker_result.get('reason', 'Unknown')}"
                }

        except Exception as e:
            logger.error(f"Error processing signal: {e}")
            return {'success': False, 'reason': f'Processing error: {str(e)}'}

    def process_market_update(self, market_data: MarketData) -> None:
        """
        Process real-time market data update.

        Args:
            market_data: Latest market data
        """
        if not self.is_trading_active:
            return

        try:
            self.last_market_update = datetime.utcnow()

            # Update execution state with current market data
            self.state.update_current_market_data(market_data)

            # Check for order fills
            self._check_order_fills()

            # Monitor open positions
            if self.portfolio_manager.has_open_position():
                self._monitor_positions(market_data)

            # Update portfolio manager with current prices
            self.portfolio_manager.update_market_prices({
                market_data.symbol: market_data.close
            })

        except Exception as e:
            logger.error(f"Error processing market update: {e}")

    def _check_order_fills(self) -> None:
        """Check for order fills and process them."""
        pending_orders = self.order_manager.get_pending_orders()

        for order in pending_orders:
            try:
                # Get order status from broker
                status_result = self.broker.get_order_status(order.broker_order_id)

                if status_result['filled_quantity'] > 0:
                    self._process_order_fill(order, status_result)

                # Check if order is completely filled
                if status_result['status'] == OrderStatus.FILLED:
                    self._complete_order(order, status_result)
                elif status_result['status'] in [OrderStatus.CANCELLED, OrderStatus.REJECTED]:
                    self._handle_order_rejection(order, status_result)

            except Exception as e:
                logger.error(f"Error checking fill for order {order.client_order_id}: {e}")

    def _process_order_fill(self, order: Order, status_result: Dict) -> None:
        """
        Process partial or complete order fill.

        Args:
            order: Order being filled
            status_result: Broker status result
        """
        try:
            # Update order fill details
            order.filled_quantity = status_result['filled_quantity']
            order.filled_price = status_result['filled_price']

            if status_result['status'] == OrderStatus.FILLED:
                order.status = OrderStatus.FILLED
                order.filled_at = datetime.utcnow()
            else:
                order.status = OrderStatus.PARTIALLY_FILLED

            # Update in database
            self._update_order_in_db(order)

            # Update portfolio manager
            if order.side == Side.BUY:
                self.portfolio_manager.add_position(
                    symbol=order.symbol,
                    quantity=order.filled_quantity,
                    entry_price=order.filled_price,
                    order_id=order.id
                )
            else:  # SELL
                self.portfolio_manager.reduce_position(
                    symbol=order.symbol,
                    quantity=order.filled_quantity,
                    exit_price=order.filled_price,
                    order_id=order.id
                )

            # Register execution with risk manager
            trade_data = {
                'symbol': order.symbol,
                'side': order.side.value,
                'quantity': order.filled_quantity,
                'price': order.filled_price,
                'timestamp': order.filled_at or datetime.utcnow(),
                'order_id': order.client_order_id
            }

            self.risk_manager.register_trade_execution(trade_data)

            # Update execution state
            self.state.record_order_filled(order)

            logger.info(f"Order fill processed: {order.client_order_id}, "
                       f"filled {order.filled_quantity} at {order.filled_price}")

        except Exception as e:
            logger.error(f"Error processing order fill: {e}")

    def _complete_order(self, order: Order, status_result: Dict) -> None:
        """
        Complete a fully filled order.

        Args:
            order: Completed order
            status_result: Final broker status
        """
        try:
            # Final fill processing if not already done
            if order.status != OrderStatus.FILLED:
                self._process_order_fill(order, status_result)

            # Remove from pending orders
            self.order_manager.complete_order(order.client_order_id)

            logger.info(f"Order completed: {order.client_order_id}")

        except Exception as e:
            logger.error(f"Error completing order: {e}")

    def _handle_order_rejection(self, order: Order, status_result: Dict) -> None:
        """
        Handle order rejection or cancellation.

        Args:
            order: Rejected order
            status_result: Broker status result
        """
        try:
            order.status = status_result['status']
            order.execution_reason = status_result.get('reason', 'Unknown rejection')

            # Update in database
            self._update_order_in_db(order)

            # Remove from pending orders
            self.order_manager.complete_order(order.client_order_id)

            # Update execution state
            self.state.record_order_rejected(order, status_result.get('reason', 'Unknown'))

            logger.warning(f"Order rejected: {order.client_order_id}, reason: {order.execution_reason}")

        except Exception as e:
            logger.error(f"Error handling order rejection: {e}")

    def _monitor_positions(self, market_data: MarketData) -> None:
        """
        Monitor open positions for stop-loss and target exits.

        Args:
            market_data: Current market data
        """
        try:
            positions = self.portfolio_manager.get_open_positions()

            for position in positions:
                if position.symbol != market_data.symbol:
                    continue

                current_price = market_data.close

                # Update unrealized P&L
                position.update_unrealized_pnl(current_price)

                # Check stop-loss trigger
                if position.stop_loss_price and current_price <= position.stop_loss_price:
                    logger.info(f"Stop-loss triggered for {position.symbol} at {current_price}")
                    self._trigger_exit_order(position, 'stop_loss', current_price)

                # Check target trigger
                elif position.target_price and current_price >= position.target_price:
                    logger.info(f"Target triggered for {position.symbol} at {current_price}")
                    self._trigger_exit_order(position, 'target', current_price)

                # Update risk manager with P&L changes
                self.risk_manager.update_pnl(
                    realized_pnl_change=Decimal('0'),
                    unrealized_pnl_total=position.unrealized_pnl
                )

        except Exception as e:
            logger.error(f"Error monitoring positions: {e}")

    def _trigger_exit_order(self, position: Position, reason: str, trigger_price: Decimal) -> None:
        """
        Trigger an exit order for a position.

        Args:
            position: Position to exit
            reason: Exit reason ('stop_loss', 'target', 'manual')
            trigger_price: Price that triggered the exit
        """
        try:
            # Create exit signal
            exit_signal = {
                'signal_type': 'EXIT',
                'symbol': position.symbol,
                'reason': reason,
                'trigger_price': float(trigger_price),
                'quantity': position.quantity,
                'side': 'SELL' if position.quantity > 0 else 'BUY'
            }

            # Create market data for exit processing
            exit_market_data = MarketData(
                symbol=position.symbol,
                timestamp=datetime.utcnow(),
                open=trigger_price,
                high=trigger_price,
                low=trigger_price,
                close=trigger_price,
                volume=1000  # Mock volume for exit
            )

            # Process exit signal
            result = self.process_signal(exit_signal, exit_market_data)

            if result['success']:
                logger.info(f"Exit order placed for {position.symbol}: {result['order_id']}")
            else:
                logger.error(f"Failed to place exit order for {position.symbol}: {result['reason']}")

        except Exception as e:
            logger.error(f"Error triggering exit order: {e}")

    def _validate_signal(self, signal: Dict) -> bool:
        """Validate signal structure and content."""
        required_fields = ['signal_type', 'symbol']
        return all(field in signal for field in required_fields)

    def _validate_market_conditions(self, market_data: MarketData) -> bool:
        """Validate current market conditions for trading."""
        # Check if market is open
        if not self.market_data_service.is_market_open():
            logger.debug("Market is closed")
            return False

        # Validate market data quality
        if market_data.close <= 0:
            logger.warning("Invalid market data - price <= 0")
            return False

        return True

    def _signal_to_order_params(self, signal: Dict, market_data: MarketData) -> Dict:
        """Convert strategy signal to order parameters."""
        # Basic signal to order conversion
        # This would be expanded based on actual signal structure
        return {
            'symbol': signal['symbol'],
            'side': Side.BUY if 'LONG' in signal.get('signal_type', '') else Side.SELL,
            'quantity': signal.get('quantity', 1),
            'price': market_data.close,  # Market order at current price
            'order_type': OrderType.MARKET,
            'stop_loss_price': signal.get('stop_loss_price'),
            'target_price': signal.get('target_price')
        }

    def _create_order(self, order_params: Dict, signal: Dict, risk_data: Dict) -> Order:
        """Create order object from parameters."""
        order = Order()
        order.symbol = order_params['symbol']
        order.side = order_params['side']
        order.order_type = order_params['order_type']
        order.quantity = order_params['quantity']
        order.price = order_params['price']
        order.client_order_id = self.order_manager.generate_client_order_id()
        order.status = OrderStatus.CREATED
        order.strategy_signal = signal.get('signal_type')
        order.created_at = datetime.utcnow()

        # Add risk data
        order.risk_data = risk_data

        return order

    def _save_order_to_db(self, order: Order) -> None:
        """Save order to database."""
        try:
            with db_manager.get_session() as session:
                session.add(order)
                session.commit()
                logger.debug(f"Order saved to database: {order.client_order_id}")
        except SQLAlchemyError as e:
            logger.error(f"Database error saving order: {e}")
            raise

    def _update_order_in_db(self, order: Order) -> None:
        """Update order in database."""
        try:
            with db_manager.get_session() as session:
                session.merge(order)
                session.commit()
                logger.debug(f"Order updated in database: {order.client_order_id}")
        except SQLAlchemyError as e:
            logger.error(f"Database error updating order: {e}")
            raise

    def get_current_state(self) -> Dict[str, Any]:
        """
        Get current execution engine state.

        Returns:
            Dict: Current state summary
        """
        return {
            'is_active': self.is_trading_active,
            'trading_date': self.current_trading_day.isoformat() if self.current_trading_day else None,
            'mode': self.mode.value,
            'broker_connected': self.broker.is_connected(),
            'pending_orders': len(self.order_manager.get_pending_orders()),
            'open_positions': self.portfolio_manager.get_open_position_count(),
            'portfolio_value': float(self.portfolio_manager.get_total_value()),
            'last_update': self.last_market_update.isoformat() if self.last_market_update else None,
            'risk_status': self.risk_manager.get_risk_status()
        }

    def get_performance_summary(self) -> Dict[str, Any]:
        """
        Get performance summary for current session.

        Returns:
            Dict: Performance metrics
        """
        return {
            'execution_state': self.state.get_session_summary(),
            'portfolio_state': self.portfolio_manager.get_portfolio_summary(),
            'risk_state': self.risk_manager.get_daily_summary()
        }