"""
Order Executor - Realistic Trade Execution Simulation.

This module simulates realistic order execution for backtesting, including:
- Market order fills at next candle open
- Slippage modeling
- Cost calculations (brokerage, taxes, exchange fees)
- Partial fill simulation (future enhancement)
- Order rejection handling

Design Principles:
- Conservative fill assumptions (next candle open)
- Realistic cost modeling
- No look-ahead bias
- Configurable slippage and costs
"""

import logging
from datetime import datetime
from decimal import Decimal
from typing import Dict, Any, Optional

from core.models.market_data import MarketData
from .cost_calculator import CostCalculator

logger = logging.getLogger(__name__)


class OrderExecutor:
    """
    Realistic order execution simulator for backtesting.

    Handles order fills with realistic assumptions:
    - Market orders filled at next candle open price
    - Slippage applied based on order direction
    - All costs calculated and deducted
    - Order validation and rejection handling
    """

    def __init__(self, cost_calculator: CostCalculator):
        """
        Initialize order executor.

        Args:
            cost_calculator: Cost calculator for slippage, brokerage, taxes
        """
        self.cost_calculator = cost_calculator
        self.execution_stats = {
            'total_orders': 0,
            'executed_orders': 0,
            'rejected_orders': 0,
            'total_slippage': Decimal('0'),
            'total_costs': Decimal('0')
        }

        logger.info("OrderExecutor initialized with realistic fill simulation")

    def execute_order(self, order: Dict, market_data: MarketData) -> Dict[str, Any]:
        """
        Execute an order against current market data.

        Args:
            order: Order details including type, symbol, quantity, price
            market_data: Current market candle for execution

        Returns:
            Dict: Execution result including fill price, costs, and success status
        """
        self.execution_stats['total_orders'] += 1

        try:
            # Validate order
            validation_result = self._validate_order(order, market_data)
            if not validation_result['valid']:
                return self._create_rejection_result(order, validation_result['reason'])

            # Determine fill price based on order type and market conditions
            fill_price = self._calculate_fill_price(order, market_data)

            # Calculate costs (slippage, brokerage, taxes)
            cost_breakdown = self.cost_calculator.calculate_total_costs(
                quantity=order['quantity'],
                price=fill_price,
                order_type=order['type'],
                symbol=order['symbol']
            )

            # Calculate gross and net amounts
            gross_amount = fill_price * order['quantity']
            net_amount = self._calculate_net_amount(gross_amount, cost_breakdown, order['type'])

            # Update statistics
            self.execution_stats['executed_orders'] += 1
            self.execution_stats['total_slippage'] += cost_breakdown['slippage_cost']
            self.execution_stats['total_costs'] += cost_breakdown['total_cost']

            # Create execution result
            execution_result = {
                'executed': True,
                'symbol': order['symbol'],
                'type': order['type'],
                'quantity': order['quantity'],
                'requested_price': order.get('price'),
                'fill_price': fill_price,
                'price': fill_price,  # For compatibility
                'gross_amount': gross_amount,
                'net_amount': net_amount,
                'costs': cost_breakdown,
                'timestamp': market_data.timestamp,
                'execution_method': 'market_order_next_open',
                'reason': order.get('reason', 'strategy_signal')
            }

            logger.info(f"Order executed: {order['type']} {order['quantity']} {order['symbol']} at {fill_price} (net: {net_amount})")
            return execution_result

        except Exception as e:
            logger.error(f"Error executing order: {e}")
            return self._create_rejection_result(order, f"Execution error: {e}")

    def _validate_order(self, order: Dict, market_data: MarketData) -> Dict[str, Any]:
        """
        Validate order parameters and market conditions.

        Args:
            order: Order to validate
            market_data: Current market data

        Returns:
            Dict: Validation result with valid flag and reason if invalid
        """
        # Check required fields
        required_fields = ['type', 'symbol', 'quantity', 'price']
        for field in required_fields:
            if field not in order:
                return {'valid': False, 'reason': f'Missing required field: {field}'}

        # Validate order type
        if order['type'] not in ['ENTRY', 'EXIT']:
            return {'valid': False, 'reason': f'Invalid order type: {order["type"]}'}

        # Validate quantity
        if order['quantity'] <= 0:
            return {'valid': False, 'reason': 'Invalid quantity: must be positive'}

        # Validate symbol matches
        if order['symbol'] != market_data.symbol:
            return {'valid': False, 'reason': f'Symbol mismatch: {order["symbol"]} != {market_data.symbol}'}

        # Validate market data quality
        if market_data.open <= 0 or market_data.volume <= 0:
            return {'valid': False, 'reason': 'Invalid market data: zero or negative open/volume'}

        # Check for extreme price movements (circuit breaker simulation)
        price_change_pct = abs(market_data.close - market_data.open) / market_data.open
        if price_change_pct > 0.1:  # 10% circuit breaker
            return {'valid': False, 'reason': f'Circuit breaker hit: {price_change_pct:.1%} price movement'}

        return {'valid': True, 'reason': 'Valid order'}

    def _calculate_fill_price(self, order: Dict, market_data: MarketData) -> Decimal:
        """
        Calculate realistic fill price for the order.

        For backtesting, we use conservative assumptions:
        - Market orders are filled at the open of the next candle
        - This avoids look-ahead bias
        - Slippage is added to the base fill price

        Args:
            order: Order details
            market_data: Market data for current candle

        Returns:
            Decimal: Fill price including slippage
        """
        # Base fill price (next candle open)
        base_price = market_data.open

        # Calculate slippage based on order direction
        if order['type'] == 'ENTRY':
            # Buy order: slippage increases price (unfavorable)
            slippage_factor = self.cost_calculator.slippage_config['buy_slippage_pct']
            fill_price = base_price * (Decimal('1') + slippage_factor)
        else:  # EXIT
            # Sell order: slippage decreases price (unfavorable)
            slippage_factor = self.cost_calculator.slippage_config['sell_slippage_pct']
            fill_price = base_price * (Decimal('1') - slippage_factor)

        # Ensure fill price is within reasonable bounds
        fill_price = max(fill_price, market_data.low)
        fill_price = min(fill_price, market_data.high)

        return fill_price

    def _calculate_net_amount(self, gross_amount: Decimal, cost_breakdown: Dict, order_type: str) -> Decimal:
        """
        Calculate net amount after costs.

        Args:
            gross_amount: Gross transaction amount
            cost_breakdown: Breakdown of all costs
            order_type: 'ENTRY' or 'EXIT'

        Returns:
            Decimal: Net amount (positive for sales, negative for purchases)
        """
        total_cost = cost_breakdown['total_cost']

        if order_type == 'ENTRY':
            # For purchases: net amount is negative (cash outflow) + costs
            return -(gross_amount + total_cost)
        else:  # EXIT
            # For sales: net amount is positive (cash inflow) - costs
            return gross_amount - total_cost

    def _create_rejection_result(self, order: Dict, reason: str) -> Dict[str, Any]:
        """
        Create rejection result for failed order.

        Args:
            order: Original order
            reason: Rejection reason

        Returns:
            Dict: Rejection result
        """
        self.execution_stats['rejected_orders'] += 1

        logger.warning(f"Order rejected: {order.get('type')} {order.get('quantity')} {order.get('symbol')} - {reason}")

        return {
            'executed': False,
            'symbol': order.get('symbol'),
            'type': order.get('type'),
            'quantity': order.get('quantity'),
            'requested_price': order.get('price'),
            'fill_price': None,
            'price': None,
            'gross_amount': Decimal('0'),
            'net_amount': Decimal('0'),
            'costs': {'total_cost': Decimal('0')},
            'timestamp': datetime.now(),
            'rejection_reason': reason,
            'reason': order.get('reason', 'strategy_signal')
        }

    def calculate_expected_fill_price(self, order: Dict, market_data: MarketData) -> Optional[Decimal]:
        """
        Calculate expected fill price without executing the order.

        Useful for strategy decision making and risk calculations.

        Args:
            order: Order details
            market_data: Current market data

        Returns:
            Decimal: Expected fill price, or None if order would be rejected
        """
        try:
            # Validate order first
            validation_result = self._validate_order(order, market_data)
            if not validation_result['valid']:
                return None

            # Calculate fill price
            return self._calculate_fill_price(order, market_data)

        except Exception as e:
            logger.error(f"Error calculating expected fill price: {e}")
            return None

    def get_execution_statistics(self) -> Dict[str, Any]:
        """
        Get order execution statistics for analysis.

        Returns:
            Dict: Execution statistics including success rate, costs, slippage
        """
        total_orders = self.execution_stats['total_orders']
        if total_orders == 0:
            success_rate = 0
        else:
            success_rate = self.execution_stats['executed_orders'] / total_orders

        return {
            'total_orders': total_orders,
            'executed_orders': self.execution_stats['executed_orders'],
            'rejected_orders': self.execution_stats['rejected_orders'],
            'success_rate': success_rate,
            'total_slippage': float(self.execution_stats['total_slippage']),
            'total_costs': float(self.execution_stats['total_costs']),
            'average_slippage': float(self.execution_stats['total_slippage'] / max(self.execution_stats['executed_orders'], 1)),
            'average_cost_per_order': float(self.execution_stats['total_costs'] / max(self.execution_stats['executed_orders'], 1))
        }

    def reset_statistics(self) -> None:
        """Reset execution statistics."""
        self.execution_stats = {
            'total_orders': 0,
            'executed_orders': 0,
            'rejected_orders': 0,
            'total_slippage': Decimal('0'),
            'total_costs': Decimal('0')
        }
        logger.info("Execution statistics reset")

    def simulate_order_impact(self, order: Dict, market_data: MarketData) -> Dict[str, Any]:
        """
        Simulate order execution without actually executing.

        Useful for strategy testing and optimization.

        Args:
            order: Order to simulate
            market_data: Market data for simulation

        Returns:
            Dict: Simulation result with expected execution details
        """
        try:
            # Validate order
            validation_result = self._validate_order(order, market_data)
            if not validation_result['valid']:
                return {
                    'executable': False,
                    'rejection_reason': validation_result['reason'],
                    'expected_fill_price': None,
                    'expected_costs': {'total_cost': Decimal('0')}
                }

            # Calculate expected fill price
            expected_fill_price = self._calculate_fill_price(order, market_data)

            # Calculate expected costs
            expected_costs = self.cost_calculator.calculate_total_costs(
                quantity=order['quantity'],
                price=expected_fill_price,
                order_type=order['type'],
                symbol=order['symbol']
            )

            return {
                'executable': True,
                'expected_fill_price': expected_fill_price,
                'expected_costs': expected_costs,
                'expected_gross_amount': expected_fill_price * order['quantity'],
                'expected_net_amount': self._calculate_net_amount(
                    expected_fill_price * order['quantity'],
                    expected_costs,
                    order['type']
                ),
                'market_conditions': {
                    'open': market_data.open,
                    'high': market_data.high,
                    'low': market_data.low,
                    'close': market_data.close,
                    'volume': market_data.volume
                }
            }

        except Exception as e:
            logger.error(f"Error simulating order impact: {e}")
            return {
                'executable': False,
                'rejection_reason': f"Simulation error: {e}",
                'expected_fill_price': None,
                'expected_costs': {'total_cost': Decimal('0')}
            }