"""
Cost Calculator - Realistic Trading Cost Modeling.

This module calculates all trading costs for realistic backtesting:
- Slippage (market impact)
- Brokerage fees
- Exchange charges
- Securities Transaction Tax (STT)
- Service Tax/GST
- Stamp duty

Design Principles:
- Accurate Indian market cost modeling
- Configurable cost parameters
- Transparent cost breakdown
- Support for different broker models
"""

import logging
from decimal import Decimal
from typing import Dict, Any, Optional

logger = logging.getLogger(__name__)


class CostCalculator:
    """
    Comprehensive trading cost calculator for Indian equity markets.

    Calculates all trading costs including slippage, brokerage, taxes,
    and exchange charges to provide realistic net P&L calculations.
    """

    def __init__(self, costs_config: Optional[Dict] = None):
        """
        Initialize cost calculator with configurable parameters.

        Args:
            costs_config: Optional cost configuration override
        """
        # Default cost configuration (Indian equity market)
        self.default_config = {
            'slippage': {
                'buy_slippage_pct': Decimal('0.0005'),    # 0.05% unfavorable slippage on buys
                'sell_slippage_pct': Decimal('0.0005'),   # 0.05% unfavorable slippage on sells
                'enabled': True
            },
            'brokerage': {
                'model': 'fixed_per_order',  # 'fixed_per_order', 'percentage', 'hybrid'
                'fixed_per_order': Decimal('20.00'),      # ₹20 per order (discount broker)
                'percentage': Decimal('0.0003'),          # 0.03% (full-service broker)
                'max_per_order': Decimal('500.00'),       # Max ₹500 per order
                'enabled': True
            },
            'exchange_charges': {
                'nse_percentage': Decimal('0.0000325'),   # 0.00325% of turnover
                'enabled': True
            },
            'clearing_charges': {
                'percentage': Decimal('0.00002'),         # 0.002% of turnover
                'enabled': True
            },
            'sebi_charges': {
                'percentage': Decimal('0.000001'),        # 0.0001% of turnover
                'enabled': True
            },
            'stt': {
                # STT only on delivery sales in equity
                'buy_percentage': Decimal('0'),            # No STT on equity buys
                'sell_percentage': Decimal('0.00025'),     # 0.025% on equity sells
                'enabled': True
            },
            'stamp_duty': {
                'buy_percentage': Decimal('0.00003'),      # 0.003% on equity buys
                'sell_percentage': Decimal('0'),           # No stamp duty on sells
                'enabled': True
            },
            'gst': {
                'percentage': Decimal('0.18'),             # 18% GST on (brokerage + exchange charges)
                'enabled': True
            }
        }

        # Merge with provided config
        self.config = self._merge_config(costs_config or {})

        # Extract slippage config for easy access
        self.slippage_config = self.config['slippage']

        logger.info(f"CostCalculator initialized with {self.config['brokerage']['model']} brokerage model")

    def _merge_config(self, custom_config: Dict) -> Dict:
        """Merge custom config with defaults."""
        config = self.default_config.copy()
        for category, settings in custom_config.items():
            if category in config:
                config[category].update(settings)
            else:
                config[category] = settings
        return config

    def calculate_total_costs(
        self,
        quantity: int,
        price: Decimal,
        order_type: str,
        symbol: str = None
    ) -> Dict[str, Decimal]:
        """
        Calculate all trading costs for an order.

        Args:
            quantity: Number of shares
            price: Price per share
            order_type: 'ENTRY' (buy) or 'EXIT' (sell)
            symbol: Trading symbol (for symbol-specific costs if needed)

        Returns:
            Dict: Breakdown of all costs
        """
        try:
            turnover = quantity * price
            is_buy = order_type == 'ENTRY'

            costs = {
                'turnover': turnover,
                'quantity': quantity,
                'price': price,
                'order_type': order_type
            }

            # Calculate each cost component
            costs.update(self._calculate_slippage(quantity, price, is_buy))
            costs.update(self._calculate_brokerage(turnover))
            costs.update(self._calculate_exchange_charges(turnover))
            costs.update(self._calculate_clearing_charges(turnover))
            costs.update(self._calculate_sebi_charges(turnover))
            costs.update(self._calculate_stt(turnover, is_buy))
            costs.update(self._calculate_stamp_duty(turnover, is_buy))

            # Calculate GST on applicable charges
            costs.update(self._calculate_gst(costs))

            # Sum total cost
            costs['total_cost'] = self._calculate_total_cost(costs)

            # Cost as percentage of turnover
            costs['total_cost_percentage'] = costs['total_cost'] / turnover if turnover > 0 else Decimal('0')

            return costs

        except Exception as e:
            logger.error(f"Error calculating costs: {e}")
            return {
                'total_cost': Decimal('0'),
                'error': str(e)
            }

    def _calculate_slippage(self, quantity: int, price: Decimal, is_buy: bool) -> Dict[str, Decimal]:
        """Calculate slippage costs."""
        if not self.config['slippage']['enabled']:
            return {'slippage_cost': Decimal('0')}

        slippage_pct = (self.config['slippage']['buy_slippage_pct'] if is_buy
                       else self.config['slippage']['sell_slippage_pct'])

        slippage_cost = quantity * price * slippage_pct

        return {
            'slippage_cost': slippage_cost,
            'slippage_percentage': slippage_pct
        }

    def _calculate_brokerage(self, turnover: Decimal) -> Dict[str, Decimal]:
        """Calculate brokerage charges."""
        if not self.config['brokerage']['enabled']:
            return {'brokerage': Decimal('0')}

        config = self.config['brokerage']

        if config['model'] == 'fixed_per_order':
            brokerage = config['fixed_per_order']

        elif config['model'] == 'percentage':
            brokerage = turnover * config['percentage']
            if config.get('max_per_order'):
                brokerage = min(brokerage, config['max_per_order'])

        elif config['model'] == 'hybrid':
            # Lesser of percentage or fixed amount
            pct_brokerage = turnover * config['percentage']
            fixed_brokerage = config['fixed_per_order']
            brokerage = min(pct_brokerage, fixed_brokerage)

        else:
            logger.error(f"Unknown brokerage model: {config['model']}")
            brokerage = Decimal('0')

        return {'brokerage': brokerage}

    def _calculate_exchange_charges(self, turnover: Decimal) -> Dict[str, Decimal]:
        """Calculate NSE exchange charges."""
        if not self.config['exchange_charges']['enabled']:
            return {'exchange_charges': Decimal('0')}

        charges = turnover * self.config['exchange_charges']['nse_percentage']
        return {'exchange_charges': charges}

    def _calculate_clearing_charges(self, turnover: Decimal) -> Dict[str, Decimal]:
        """Calculate clearing charges."""
        if not self.config['clearing_charges']['enabled']:
            return {'clearing_charges': Decimal('0')}

        charges = turnover * self.config['clearing_charges']['percentage']
        return {'clearing_charges': charges}

    def _calculate_sebi_charges(self, turnover: Decimal) -> Dict[str, Decimal]:
        """Calculate SEBI charges."""
        if not self.config['sebi_charges']['enabled']:
            return {'sebi_charges': Decimal('0')}

        charges = turnover * self.config['sebi_charges']['percentage']
        return {'sebi_charges': charges}

    def _calculate_stt(self, turnover: Decimal, is_buy: bool) -> Dict[str, Decimal]:
        """Calculate Securities Transaction Tax."""
        if not self.config['stt']['enabled']:
            return {'stt': Decimal('0')}

        stt_pct = (self.config['stt']['buy_percentage'] if is_buy
                  else self.config['stt']['sell_percentage'])

        stt = turnover * stt_pct
        return {'stt': stt}

    def _calculate_stamp_duty(self, turnover: Decimal, is_buy: bool) -> Dict[str, Decimal]:
        """Calculate stamp duty."""
        if not self.config['stamp_duty']['enabled']:
            return {'stamp_duty': Decimal('0')}

        stamp_pct = (self.config['stamp_duty']['buy_percentage'] if is_buy
                    else self.config['stamp_duty']['sell_percentage'])

        stamp_duty = turnover * stamp_pct
        return {'stamp_duty': stamp_duty}

    def _calculate_gst(self, costs: Dict) -> Dict[str, Decimal]:
        """Calculate GST on applicable charges."""
        if not self.config['gst']['enabled']:
            return {'gst': Decimal('0')}

        # GST applies to brokerage + exchange charges + clearing charges + SEBI charges
        taxable_amount = (costs.get('brokerage', Decimal('0')) +
                         costs.get('exchange_charges', Decimal('0')) +
                         costs.get('clearing_charges', Decimal('0')) +
                         costs.get('sebi_charges', Decimal('0')))

        gst = taxable_amount * self.config['gst']['percentage']
        return {
            'gst': gst,
            'taxable_amount': taxable_amount
        }

    def _calculate_total_cost(self, costs: Dict) -> Decimal:
        """Calculate total cost from all components."""
        cost_components = [
            'slippage_cost',
            'brokerage',
            'exchange_charges',
            'clearing_charges',
            'sebi_charges',
            'stt',
            'stamp_duty',
            'gst'
        ]

        total = Decimal('0')
        for component in cost_components:
            total += costs.get(component, Decimal('0'))

        return total

    def get_cost_breakdown_summary(self, costs: Dict) -> Dict[str, Any]:
        """Get a human-readable cost breakdown summary."""
        total_cost = costs.get('total_cost', Decimal('0'))
        turnover = costs.get('turnover', Decimal('1'))

        breakdown = {
            'total_cost': float(total_cost),
            'total_percentage': float(total_cost / turnover * 100),
            'components': {}
        }

        # Add each component with percentage
        components = ['slippage_cost', 'brokerage', 'exchange_charges', 'clearing_charges',
                     'sebi_charges', 'stt', 'stamp_duty', 'gst']

        for component in components:
            amount = costs.get(component, Decimal('0'))
            if amount > 0:
                breakdown['components'][component] = {
                    'amount': float(amount),
                    'percentage': float(amount / turnover * 100)
                }

        return breakdown

    def calculate_breakeven_price(self, entry_price: Decimal, quantity: int) -> Dict[str, Decimal]:
        """
        Calculate breakeven price considering round-trip costs.

        Args:
            entry_price: Entry price per share
            quantity: Number of shares

        Returns:
            Dict: Breakeven analysis including required price movement
        """
        # Calculate entry costs
        entry_costs = self.calculate_total_costs(quantity, entry_price, 'ENTRY')

        # Calculate exit costs (estimate using entry price)
        exit_costs = self.calculate_total_costs(quantity, entry_price, 'EXIT')

        # Total round-trip costs
        total_costs = entry_costs['total_cost'] + exit_costs['total_cost']

        # Breakeven price (entry price + costs per share)
        cost_per_share = total_costs / quantity
        breakeven_price = entry_price + cost_per_share

        # Required price movement
        required_movement = breakeven_price - entry_price
        required_movement_pct = required_movement / entry_price

        return {
            'entry_price': entry_price,
            'entry_costs': entry_costs['total_cost'],
            'exit_costs': exit_costs['total_cost'],
            'total_costs': total_costs,
            'cost_per_share': cost_per_share,
            'breakeven_price': breakeven_price,
            'required_movement': required_movement,
            'required_movement_percentage': required_movement_pct
        }

    def optimize_position_size_for_costs(
        self,
        available_capital: Decimal,
        entry_price: Decimal,
        max_cost_percentage: Decimal = Decimal('0.02')  # 2% max cost
    ) -> Dict[str, Any]:
        """
        Optimize position size considering cost efficiency.

        Args:
            available_capital: Available capital for trade
            entry_price: Entry price per share
            max_cost_percentage: Maximum acceptable cost as % of position value

        Returns:
            Dict: Optimal position size analysis
        """
        # Start with maximum position based on capital
        max_quantity = int(available_capital / entry_price)

        optimal_quantity = max_quantity
        min_cost_per_share = None

        # Test different position sizes to find cost-optimal size
        test_quantities = [
            int(max_quantity * 0.5),   # 50%
            int(max_quantity * 0.75),  # 75%
            max_quantity,              # 100%
        ]

        results = []

        for quantity in test_quantities:
            if quantity < 1:
                continue

            costs = self.calculate_total_costs(quantity, entry_price, 'ENTRY')
            position_value = quantity * entry_price
            cost_percentage = costs['total_cost'] / position_value

            cost_per_share = costs['total_cost'] / quantity

            results.append({
                'quantity': quantity,
                'position_value': position_value,
                'total_cost': costs['total_cost'],
                'cost_percentage': cost_percentage,
                'cost_per_share': cost_per_share
            })

            # Check if this is within acceptable cost limits
            if cost_percentage <= max_cost_percentage:
                if min_cost_per_share is None or cost_per_share < min_cost_per_share:
                    optimal_quantity = quantity
                    min_cost_per_share = cost_per_share

        return {
            'optimal_quantity': optimal_quantity,
            'analysis': results,
            'max_acceptable_cost_pct': float(max_cost_percentage * 100),
            'recommendation': 'cost_efficient' if optimal_quantity == max_quantity else 'cost_constrained'
        }

    def get_cost_config_summary(self) -> Dict[str, Any]:
        """Get current cost configuration summary."""
        return {
            'slippage': {
                'buy_pct': float(self.config['slippage']['buy_slippage_pct'] * 100),
                'sell_pct': float(self.config['slippage']['sell_slippage_pct'] * 100),
                'enabled': self.config['slippage']['enabled']
            },
            'brokerage': {
                'model': self.config['brokerage']['model'],
                'fixed_amount': float(self.config['brokerage'].get('fixed_per_order', 0)),
                'percentage': float(self.config['brokerage'].get('percentage', 0) * 100),
                'enabled': self.config['brokerage']['enabled']
            },
            'total_charges_estimate': {
                'typical_percentage': float(
                    self.config['exchange_charges']['nse_percentage'] +
                    self.config['clearing_charges']['percentage'] +
                    self.config['sebi_charges']['percentage'] +
                    self.config['stt']['sell_percentage'] +
                    self.config['stamp_duty']['buy_percentage']
                ) * 100,
                'note': 'Excluding brokerage and GST'
            }
        }