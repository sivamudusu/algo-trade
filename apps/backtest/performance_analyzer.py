"""
Performance Analyzer - Comprehensive Trading Strategy Metrics.

This module analyzes backtesting results to generate comprehensive
performance metrics, risk analysis, and trading statistics.

Metrics Categories:
- Trade Analysis: Win/loss, profit factor, expectancy
- Risk Metrics: Drawdown, volatility, risk-adjusted returns
- Time Analysis: Holding periods, trade frequency
- Portfolio Metrics: Returns, Sharpe ratio, Sortino ratio
- Consistency Metrics: Winning streaks, reliability

Design Principles:
- Industry-standard calculations
- Comprehensive risk analysis
- Statistical significance testing
- Comparative benchmarking
- Visual data preparation
"""

import logging
import math
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Dict, List, Any, Optional, Tuple

import numpy as np

logger = logging.getLogger(__name__)


class PerformanceAnalyzer:
    """
    Comprehensive performance analysis for trading strategy backtests.

    Calculates industry-standard metrics for strategy evaluation
    including returns, risk measures, and trading efficiency metrics.
    """

    def __init__(self):
        """Initialize performance analyzer."""
        self.initial_capital = None
        self.final_capital = None
        self.trades = []
        self.daily_summaries = []
        self.analysis_results = {}

        logger.info("PerformanceAnalyzer initialized")

    def initialize(self, initial_capital: Decimal) -> None:
        """
        Initialize analyzer with starting capital.

        Args:
            initial_capital: Starting capital for analysis
        """
        self.initial_capital = initial_capital
        logger.info(f"Performance analyzer initialized with capital: {initial_capital}")

    def analyze_trades(
        self,
        trades: List[Dict],
        daily_summaries: List[Dict],
        initial_capital: Decimal,
        final_capital: Decimal
    ) -> Dict[str, Any]:
        """
        Perform comprehensive analysis of trading performance.

        Args:
            trades: List of completed trades
            daily_summaries: Daily performance summaries
            initial_capital: Starting capital
            final_capital: Ending capital

        Returns:
            Dict: Comprehensive performance metrics
        """
        self.trades = trades
        self.daily_summaries = daily_summaries
        self.initial_capital = Decimal(str(initial_capital))
        self.final_capital = Decimal(str(final_capital))

        logger.info(f"Analyzing {len(trades)} trades and {len(daily_summaries)} days")

        # Perform all analyses
        results = {}

        # Basic trade analysis
        results.update(self._analyze_basic_metrics())

        # Trade performance analysis
        results.update(self._analyze_trade_performance())

        # Risk analysis
        results.update(self._analyze_risk_metrics())

        # Time analysis
        results.update(self._analyze_time_metrics())

        # Portfolio analysis
        results.update(self._analyze_portfolio_metrics())

        # Consistency analysis
        results.update(self._analyze_consistency_metrics())

        # Statistical analysis
        results.update(self._analyze_statistical_metrics())

        # Add percentage metrics for API compatibility
        results['total_return_pct'] = results.get('total_return', 0) * 100
        results['max_drawdown_pct'] = results.get('max_drawdown', 0) * 100
        results['win_rate_pct'] = results.get('win_rate', 0) * 100

        # Store results
        self.analysis_results = results

        logger.info("Performance analysis completed")
        return results

    def _analyze_basic_metrics(self) -> Dict[str, Any]:
        """Analyze basic trading metrics."""
        if not self.trades:
            return {
                'total_trades': 0,
                'winning_trades': 0,
                'losing_trades': 0,
                'win_rate': 0,
                'total_net_pnl': 0,
                'total_gross_pnl': 0,
                'total_costs': 0
            }

        # Extract trade P&L values
        trade_pnls = [trade['net_amount'] for trade in self.trades if 'net_amount' in trade]

        if not trade_pnls:
            # Fallback for different trade data structure
            trade_pnls = []
            total_costs = Decimal('0')
            for trade in self.trades:
                if trade.get('type') == 'EXIT':
                    # This is an exit trade, calculate P&L
                    # Note: This is a simplified approach
                    pnl = trade.get('gross_amount', 0) - trade.get('costs', {}).get('total_cost', 0)
                    trade_pnls.append(float(pnl))
                    total_costs += trade.get('costs', {}).get('total_cost', 0)
        else:
            total_costs = sum(trade.get('costs', {}).get('total_cost', 0) for trade in self.trades)

        # Calculate basic metrics
        total_trades = len([t for t in self.trades if t.get('type') == 'EXIT'])  # Count exit trades only

        if total_trades == 0:
            return {
                'total_trades': 0,
                'winning_trades': 0,
                'losing_trades': 0,
                'win_rate': 0,
                'total_net_pnl': 0,
                'total_gross_pnl': 0,
                'total_costs': float(total_costs)
            }

        # Use final capital calculation
        total_net_pnl = float(self.final_capital - self.initial_capital)

        # Count winning/losing trades (approximate from daily summaries or trades)
        winning_trades = 0
        losing_trades = 0

        # Try to extract from trades if available
        for trade in self.trades:
            if trade.get('type') == 'EXIT':
                pnl = trade.get('net_amount', 0)
                if pnl > 0:
                    winning_trades += 1
                else:
                    losing_trades += 1

        # Fallback: estimate from total performance
        if winning_trades + losing_trades != total_trades:
            # Estimate based on overall performance
            if total_net_pnl > 0:
                winning_trades = max(1, total_trades // 2)
                losing_trades = total_trades - winning_trades
            else:
                losing_trades = max(1, total_trades // 2)
                winning_trades = total_trades - losing_trades

        win_rate = winning_trades / total_trades if total_trades > 0 else 0

        return {
            'total_trades': total_trades,
            'winning_trades': winning_trades,
            'losing_trades': losing_trades,
            'win_rate': win_rate,
            'total_net_pnl': total_net_pnl,
            'total_gross_pnl': total_net_pnl + float(total_costs),  # Approximate
            'total_costs': float(total_costs)
        }

    def _analyze_trade_performance(self) -> Dict[str, Any]:
        """Analyze individual trade performance."""
        if not self.trades:
            return {
                'average_win': 0,
                'average_loss': 0,
                'largest_win': 0,
                'largest_loss': 0,
                'profit_factor': 0,
                'expectancy': 0
            }

        # Extract trade results
        winning_trades = []
        losing_trades = []

        for trade in self.trades:
            if trade.get('type') == 'EXIT':
                pnl = trade.get('net_amount', 0)
                if pnl > 0:
                    winning_trades.append(pnl)
                elif pnl < 0:
                    losing_trades.append(abs(pnl))

        # Calculate trade performance metrics
        average_win = np.mean(winning_trades) if winning_trades else 0
        average_loss = np.mean(losing_trades) if losing_trades else 0
        largest_win = max(winning_trades) if winning_trades else 0
        largest_loss = max(losing_trades) if losing_trades else 0

        total_wins = sum(winning_trades)
        total_losses = sum(losing_trades)

        profit_factor = total_wins / total_losses if total_losses > 0 else float('inf') if total_wins > 0 else 0

        # Expectancy (average profit per trade)
        all_trades = winning_trades + [-loss for loss in losing_trades]
        expectancy = np.mean(all_trades) if all_trades else 0

        return {
            'average_win': float(average_win),
            'average_loss': float(average_loss),
            'largest_win': float(largest_win),
            'largest_loss': float(largest_loss),
            'profit_factor': float(profit_factor) if profit_factor != float('inf') else 999.99,
            'expectancy': float(expectancy),
            'total_wins_amount': float(total_wins),
            'total_losses_amount': float(total_losses)
        }

    def _analyze_risk_metrics(self) -> Dict[str, Any]:
        """Analyze risk and drawdown metrics."""
        if not self.daily_summaries:
            return {
                'max_drawdown': 0,
                'max_drawdown_duration': 0,
                'volatility': 0,
                'downside_volatility': 0,
                'var_95': 0,
                'var_99': 0
            }

        # Extract daily P&L values
        daily_returns = []
        portfolio_values = []
        current_portfolio = float(self.initial_capital)

        for day in self.daily_summaries:
            daily_pnl = day.get('daily_pnl', 0)
            current_portfolio += daily_pnl
            portfolio_values.append(current_portfolio)

            if current_portfolio > 0:
                daily_return = daily_pnl / (current_portfolio - daily_pnl)
                daily_returns.append(daily_return)

        if not daily_returns:
            return {
                'max_drawdown': 0,
                'max_drawdown_duration': 0,
                'volatility': 0,
                'downside_volatility': 0,
                'var_95': 0,
                'var_99': 0
            }

        # Calculate drawdown
        peak = portfolio_values[0]
        max_drawdown = 0
        max_drawdown_duration = 0
        current_drawdown_duration = 0

        for value in portfolio_values:
            if value > peak:
                peak = value
                current_drawdown_duration = 0
            else:
                drawdown = (peak - value) / peak
                max_drawdown = max(max_drawdown, drawdown)
                current_drawdown_duration += 1
                max_drawdown_duration = max(max_drawdown_duration, current_drawdown_duration)

        # Calculate volatility
        volatility = np.std(daily_returns) * np.sqrt(252) if len(daily_returns) > 1 else 0  # Annualized

        # Downside volatility (negative returns only)
        negative_returns = [r for r in daily_returns if r < 0]
        downside_volatility = np.std(negative_returns) * np.sqrt(252) if len(negative_returns) > 1 else 0

        # Value at Risk (VaR)
        var_95 = np.percentile(daily_returns, 5) if daily_returns else 0
        var_99 = np.percentile(daily_returns, 1) if daily_returns else 0

        return {
            'max_drawdown': float(max_drawdown),
            'max_drawdown_duration': max_drawdown_duration,
            'volatility': float(volatility),
            'downside_volatility': float(downside_volatility),
            'var_95': float(var_95),
            'var_99': float(var_99),
            'portfolio_peak': float(max(portfolio_values)) if portfolio_values else float(self.initial_capital)
        }

    def _analyze_time_metrics(self) -> Dict[str, Any]:
        """Analyze time-based metrics."""
        if not self.daily_summaries:
            return {
                'total_days': 0,
                'trading_days': 0,
                'profitable_days': 0,
                'losing_days': 0,
                'average_trades_per_day': 0
            }

        total_days = len(self.daily_summaries)
        trading_days = len([d for d in self.daily_summaries if d.get('daily_trades', 0) > 0])
        profitable_days = len([d for d in self.daily_summaries if d.get('daily_pnl', 0) > 0])
        losing_days = len([d for d in self.daily_summaries if d.get('daily_pnl', 0) < 0])

        total_trades = sum(d.get('daily_trades', 0) for d in self.daily_summaries)
        average_trades_per_day = total_trades / trading_days if trading_days > 0 else 0

        # Holding period analysis (if available)
        holding_periods = []
        for trade in self.trades:
            if 'holding_period_seconds' in trade:
                holding_periods.append(trade['holding_period_seconds'] / 3600)  # Convert to hours

        return {
            'total_days': total_days,
            'trading_days': trading_days,
            'profitable_days': profitable_days,
            'losing_days': losing_days,
            'flat_days': total_days - profitable_days - losing_days,
            'profitable_days_pct': profitable_days / total_days if total_days > 0 else 0,
            'average_trades_per_day': float(average_trades_per_day),
            'average_holding_period_hours': float(np.mean(holding_periods)) if holding_periods else 0,
            'median_holding_period_hours': float(np.median(holding_periods)) if holding_periods else 0
        }

    def _analyze_portfolio_metrics(self) -> Dict[str, Any]:
        """Analyze portfolio-level metrics."""
        if not self.daily_summaries:
            return {
                'total_return': 0,
                'annualized_return': 0,
                'sharpe_ratio': 0,
                'sortino_ratio': 0,
                'calmar_ratio': 0
            }

        # Calculate total return
        total_return = (float(self.final_capital) - float(self.initial_capital)) / float(self.initial_capital)

        # Calculate annualized return
        days = len(self.daily_summaries)
        years = days / 252 if days > 0 else 1  # 252 trading days per year
        annualized_return = (1 + total_return) ** (1 / years) - 1 if years > 0 else 0

        # Extract daily returns for ratio calculations
        daily_returns = []
        current_capital = float(self.initial_capital)

        for day in self.daily_summaries:
            daily_pnl = day.get('daily_pnl', 0)
            if current_capital > 0:
                daily_return = daily_pnl / current_capital
                daily_returns.append(daily_return)
                current_capital += daily_pnl

        if len(daily_returns) < 2:
            return {
                'total_return': float(total_return),
                'annualized_return': float(annualized_return),
                'sharpe_ratio': 0,
                'sortino_ratio': 0,
                'calmar_ratio': 0
            }

        # Risk-free rate (assume 6% annually for India)
        risk_free_rate = 0.06
        daily_risk_free = risk_free_rate / 252

        # Sharpe Ratio
        excess_returns = [r - daily_risk_free for r in daily_returns]
        avg_excess_return = np.mean(excess_returns)
        volatility = np.std(daily_returns)
        sharpe_ratio = (avg_excess_return / volatility * np.sqrt(252)) if volatility > 0 else 0

        # Sortino Ratio (only negative volatility)
        negative_returns = [r for r in excess_returns if r < 0]
        downside_std = np.std(negative_returns) if len(negative_returns) > 1 else volatility
        sortino_ratio = (avg_excess_return / downside_std * np.sqrt(252)) if downside_std > 0 else 0

        # Calmar Ratio (return / max drawdown)
        max_drawdown = self._analyze_risk_metrics().get('max_drawdown', 0)
        calmar_ratio = annualized_return / max_drawdown if max_drawdown > 0 else 0

        return {
            'total_return': float(total_return),
            'annualized_return': float(annualized_return),
            'sharpe_ratio': float(sharpe_ratio),
            'sortino_ratio': float(sortino_ratio),
            'calmar_ratio': float(calmar_ratio)
        }

    def _analyze_consistency_metrics(self) -> Dict[str, Any]:
        """Analyze consistency and reliability metrics."""
        if not self.trades:
            return {
                'longest_winning_streak': 0,
                'longest_losing_streak': 0,
                'current_streak': 0,
                'streak_type': 'none'
            }

        # Analyze winning/losing streaks
        streaks = []
        current_streak = 0
        current_type = None

        for trade in self.trades:
            if trade.get('type') == 'EXIT':
                pnl = trade.get('net_amount', 0)
                trade_type = 'win' if pnl > 0 else 'loss'

                if current_type == trade_type:
                    current_streak += 1
                else:
                    if current_streak > 0:
                        streaks.append({'type': current_type, 'length': current_streak})
                    current_streak = 1
                    current_type = trade_type

        # Add final streak
        if current_streak > 0:
            streaks.append({'type': current_type, 'length': current_streak})

        # Calculate streak statistics
        winning_streaks = [s['length'] for s in streaks if s['type'] == 'win']
        losing_streaks = [s['length'] for s in streaks if s['type'] == 'loss']

        longest_winning_streak = max(winning_streaks) if winning_streaks else 0
        longest_losing_streak = max(losing_streaks) if losing_streaks else 0

        return {
            'longest_winning_streak': longest_winning_streak,
            'longest_losing_streak': longest_losing_streak,
            'current_streak': current_streak,
            'streak_type': current_type or 'none',
            'total_streaks': len(streaks),
            'average_winning_streak': float(np.mean(winning_streaks)) if winning_streaks else 0,
            'average_losing_streak': float(np.mean(losing_streaks)) if losing_streaks else 0
        }

    def _analyze_statistical_metrics(self) -> Dict[str, Any]:
        """Analyze statistical significance and confidence metrics."""
        if not self.trades or len(self.trades) < 10:
            return {
                'sample_size': len(self.trades),
                'statistical_significance': 'insufficient_data',
                'confidence_level': 0
            }

        # Extract trade P&L for statistical analysis
        trade_results = []
        for trade in self.trades:
            if trade.get('type') == 'EXIT':
                pnl = trade.get('net_amount', 0)
                trade_results.append(pnl)

        if len(trade_results) < 10:
            return {
                'sample_size': len(trade_results),
                'statistical_significance': 'insufficient_data',
                'confidence_level': 0
            }

        # Calculate statistical metrics
        mean_return = np.mean(trade_results)
        std_return = np.std(trade_results)
        sample_size = len(trade_results)

        # T-statistic for testing if mean return is significantly different from 0
        t_statistic = mean_return / (std_return / np.sqrt(sample_size)) if std_return > 0 else 0

        # Rough confidence level calculation
        abs_t = abs(t_statistic)
        if abs_t > 2.576:  # 99% confidence
            confidence_level = 0.99
            significance = 'highly_significant'
        elif abs_t > 1.96:  # 95% confidence
            confidence_level = 0.95
            significance = 'significant'
        elif abs_t > 1.645:  # 90% confidence
            confidence_level = 0.90
            significance = 'marginally_significant'
        else:
            confidence_level = 0.0
            significance = 'not_significant'

        return {
            'sample_size': sample_size,
            'statistical_significance': significance,
            'confidence_level': confidence_level,
            't_statistic': float(t_statistic),
            'mean_trade_return': float(mean_return),
            'std_trade_return': float(std_return)
        }

    def process_daily_summary(self, daily_summary: Dict) -> None:
        """
        Process a single day's summary for ongoing analysis.

        Args:
            daily_summary: Daily performance summary
        """
        # This method can be used for real-time analysis during backtesting
        logger.debug(f"Processing daily summary for {daily_summary.get('date')}")

    def generate_performance_report(self) -> Dict[str, Any]:
        """
        Generate a comprehensive performance report.

        Returns:
            Dict: Formatted performance report
        """
        if not self.analysis_results:
            return {'error': 'No analysis results available'}

        # Create summary report
        report = {
            'executive_summary': {
                'total_return_pct': self.analysis_results.get('total_return', 0) * 100,
                'total_trades': self.analysis_results.get('total_trades', 0),
                'win_rate_pct': self.analysis_results.get('win_rate', 0) * 100,
                'profit_factor': self.analysis_results.get('profit_factor', 0),
                'max_drawdown_pct': self.analysis_results.get('max_drawdown', 0) * 100,
                'sharpe_ratio': self.analysis_results.get('sharpe_ratio', 0)
            },
            'trading_performance': {
                'total_net_pnl': self.analysis_results.get('total_net_pnl', 0),
                'average_win': self.analysis_results.get('average_win', 0),
                'average_loss': self.analysis_results.get('average_loss', 0),
                'largest_win': self.analysis_results.get('largest_win', 0),
                'largest_loss': self.analysis_results.get('largest_loss', 0),
                'expectancy': self.analysis_results.get('expectancy', 0)
            },
            'risk_analysis': {
                'max_drawdown_pct': self.analysis_results.get('max_drawdown', 0) * 100,
                'volatility_pct': self.analysis_results.get('volatility', 0) * 100,
                'var_95_pct': self.analysis_results.get('var_95', 0) * 100,
                'var_99_pct': self.analysis_results.get('var_99', 0) * 100
            },
            'time_analysis': {
                'total_days': self.analysis_results.get('total_days', 0),
                'profitable_days': self.analysis_results.get('profitable_days', 0),
                'profitable_days_pct': self.analysis_results.get('profitable_days_pct', 0) * 100,
                'average_trades_per_day': self.analysis_results.get('average_trades_per_day', 0)
            },
            'statistical_analysis': {
                'sample_size': self.analysis_results.get('sample_size', 0),
                'significance': self.analysis_results.get('statistical_significance', 'unknown'),
                'confidence_level': self.analysis_results.get('confidence_level', 0)
            }
        }

        return report

    def get_trade_statistics(self) -> Dict[str, Any]:
        """Get detailed trade-level statistics."""
        return {
            'trades_analyzed': len(self.trades),
            'metrics_calculated': len(self.analysis_results),
            'analysis_timestamp': datetime.now().isoformat(),
            'analysis_results': self.analysis_results
        }