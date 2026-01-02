"""
Core Backtesting Engine - Historical Strategy Simulation.

This module implements the primary backtesting engine that simulates trading
strategy performance against historical market data with realistic execution,
costs, and risk management.

Design Principles:
- Candle-by-candle execution to avoid look-ahead bias
- Full risk management integration
- Realistic cost modeling
- Comprehensive state tracking
- Daily reset and management
"""

import logging
from datetime import datetime, date, timedelta
from decimal import Decimal
from typing import Dict, List, Optional, Tuple, Any

import pandas as pd

from core.strategy.vwap_mean_reversion import VWAPMeanReversionStrategy
from core.strategy.signal_generator import SignalType
from core.risk.risk_manager import RiskManager
from core.market_data.market_data_service import MarketDataService
from core.models.market_data import MarketData
from core.models.trading import Position, Order, Trade
from .order_executor import OrderExecutor
from .state_manager import BacktestStateManager
from .cost_calculator import CostCalculator
from .performance_analyzer import PerformanceAnalyzer

logger = logging.getLogger(__name__)


class BacktestEngine:
    """
    Core backtesting engine for strategy simulation.

    Orchestrates the entire backtesting process including:
    - Historical data replay
    - Strategy signal generation
    - Risk management validation
    - Order execution simulation
    - Performance tracking and analysis
    """

    def __init__(
        self,
        strategy: Optional[VWAPMeanReversionStrategy] = None,
        initial_capital: Decimal = Decimal('100000.00'),
        symbol: str = "RELIANCE.NS",
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        timeframe: str = '5m',
        costs_config: Optional[Dict] = None
    ):
        """
        Initialize the backtesting engine.

        Args:
            strategy: Trading strategy instance (defaults to VWAPMeanReversionStrategy)
            initial_capital: Starting capital for backtest
            symbol: Symbol to trade
            start_date: Backtest start date (YYYY-MM-DD)
            end_date: Backtest end date (YYYY-MM-DD)
            timeframe: Data timeframe ('5m', '1h', '1d')
            costs_config: Cost configuration override
        """
        # Core components
        self.strategy = strategy or VWAPMeanReversionStrategy()
        self.initial_capital = initial_capital
        self.symbol = symbol
        self.timeframe = timeframe

        # Date range
        self.start_date = start_date or (date.today() - timedelta(days=30)).isoformat()
        self.end_date = end_date or date.today().isoformat()

        # Initialize components
        self.market_data_service = MarketDataService()
        self.cost_calculator = CostCalculator(costs_config)
        self.order_executor = OrderExecutor(self.cost_calculator)
        self.state_manager = BacktestStateManager(initial_capital)
        self.performance_analyzer = PerformanceAnalyzer()

        # Risk manager for validation
        self.risk_manager = RiskManager()

        # Backtest state
        self.current_date = None
        self.current_candle = None
        self.backtest_data = None
        self.is_running = False

        # Results tracking
        self.results = {
            'trades': [],
            'daily_summary': [],
            'performance_metrics': {},
            'risk_events': [],
            'backtest_info': {}
        }

        # Activate strategy for backtesting
        self.strategy.activate_strategy()
        
        logger.info(f"BacktestEngine initialized: {symbol} from {self.start_date} to {self.end_date}")

    def run_backtest(self) -> Dict[str, Any]:
        """
        Execute the complete backtesting simulation.

        Returns:
            Dict: Comprehensive backtest results including trades, performance metrics,
                 and risk analysis
        """
        try:
            logger.info(f"Starting backtest for {self.symbol}")
            self.is_running = True

            # Step 1: Load and validate historical data
            self._load_historical_data()

            # Step 2: Initialize backtest state
            self._initialize_backtest_state()

            # Step 3: Run main simulation loop
            self._execute_simulation_loop()

            # Step 4: Finalize and analyze results
            self._finalize_results()

            # Step 5: Generate performance analysis
            self._generate_performance_analysis()

            logger.info(f"Backtest completed successfully. Processed {len(self.backtest_data)} candles")
            return self.results

        except Exception as e:
            logger.error(f"Backtest failed: {e}")
            self.results['error'] = str(e)
            return self.results

        finally:
            self.is_running = False

    def _load_historical_data(self) -> None:
        """Load and validate historical market data for backtesting."""
        logger.info(f"Loading historical data for {self.symbol}")

        # Fetch historical data
        self.backtest_data = self.market_data_service.get_historical_data(
            symbol=self.symbol,
            start_date=self.start_date,
            end_date=self.end_date,
            interval=self.timeframe
        )

        if self.backtest_data.empty:
            raise ValueError(f"No historical data found for {self.symbol} from {self.start_date} to {self.end_date}")

        # Validate data quality
        required_columns = ['timestamp', 'open', 'high', 'low', 'close', 'volume']
        missing_columns = set(required_columns) - set(self.backtest_data.columns)
        if missing_columns:
            raise ValueError(f"Missing required columns in historical data: {missing_columns}")

        # Sort by timestamp to ensure chronological order
        self.backtest_data = self.backtest_data.sort_values('timestamp').reset_index(drop=True)

        logger.info(f"Loaded {len(self.backtest_data)} candles from {self.backtest_data.iloc[0]['timestamp']} to {self.backtest_data.iloc[-1]['timestamp']}")

        # Store backtest info
        self.results['backtest_info'] = {
            'symbol': self.symbol,
            'start_date': str(self.backtest_data.iloc[0]['timestamp']),
            'end_date': str(self.backtest_data.iloc[-1]['timestamp']),
            'timeframe': self.timeframe,
            'total_candles': len(self.backtest_data),
            'initial_capital': float(self.initial_capital),
            'strategy': self.strategy.__class__.__name__
        }

    def _initialize_backtest_state(self) -> None:
        """Initialize all components for backtesting."""
        # Initialize state manager
        self.state_manager.initialize(self.initial_capital)

        # Initialize performance analyzer
        self.performance_analyzer.initialize(self.initial_capital)

        # Start first trading day
        first_date = pd.to_datetime(self.backtest_data.iloc[0]['timestamp']).date()
        result = self.risk_manager.start_trading_day(self.initial_capital, trading_date=first_date)
        if not result['success']:
            raise RuntimeError(f"Failed to start risk manager: {result['message']}")

        logger.info("Backtest state initialized successfully")

    def _execute_simulation_loop(self) -> None:
        """Execute the main candle-by-candle simulation loop."""
        current_date = None
        processed_candles = 0

        for index, row in self.backtest_data.iterrows():
            try:
                # Create MarketData object for current candle
                candle_data = self._create_market_data_from_row(row)
                candle_date = candle_data.timestamp.date()

                # Check for new trading day
                if current_date != candle_date:
                    if current_date is not None:
                        # End previous trading day
                        self._end_trading_day(current_date)

                    # Start new trading day
                    self._start_new_trading_day(candle_date)
                    current_date = candle_date

                # Process current candle
                self._process_candle(candle_data, index)
                processed_candles += 1

                # Log progress periodically
                if processed_candles % 100 == 0:
                    logger.debug(f"Processed {processed_candles} candles, current: {candle_data.timestamp}")

            except Exception as e:
                logger.error(f"Error processing candle at index {index}: {e}")
                # Continue with next candle rather than failing entire backtest
                continue

        # End final trading day
        if current_date:
            self._end_trading_day(current_date)

        logger.info(f"Simulation loop completed. Processed {processed_candles} candles")

    def _create_market_data_from_row(self, row: pd.Series) -> MarketData:
        """Create MarketData object from DataFrame row."""
        ts = pd.to_datetime(row['timestamp'])
        
        # Ensure timestamp is floored to 5m if that's the timeframe
        if self.timeframe == '5m':
            ts = ts.replace(minute=(ts.minute // 5) * 5, second=0, microsecond=0)
            
        return MarketData(
            symbol=self.symbol,
            timestamp=ts,
            timeframe=self.timeframe,
            open=Decimal(str(row['open'])),
            high=Decimal(str(row['high'])),
            low=Decimal(str(row['low'])),
            close=Decimal(str(row['close'])),
            volume=int(row['volume'])
        )

    def _start_new_trading_day(self, trading_date: date) -> None:
        """Initialize a new trading day."""
        logger.debug(f"Starting new trading day: {trading_date}")

        # Start risk manager for new day
        current_capital = self.state_manager.get_current_capital()
        result = self.risk_manager.start_trading_day(current_capital, trading_date=trading_date)
        if not result['success']:
            logger.warning(f"Risk manager start failed: {result['message']}")

        # Reset strategy for new day
        self.strategy.reset_for_new_day()

        # Reset state manager for new day
        self.state_manager.start_new_day(trading_date)

        # Track daily start
        self.current_date = trading_date

    def _end_trading_day(self, trading_date: date) -> None:
        """Finalize trading day and update daily summary."""
        logger.debug(f"Ending trading day: {trading_date}")

        # Close any open positions (time-based exit)
        self._process_end_of_day_exits()

        # Get daily summary
        daily_summary = self.state_manager.get_daily_summary()
        daily_summary['trading_date'] = trading_date.isoformat()
        self.results['daily_summary'].append(daily_summary)

        # End risk manager day
        self.risk_manager.end_trading_day(trading_date=trading_date)

        # Update performance analyzer
        self.performance_analyzer.process_daily_summary(daily_summary)

    def _process_candle(self, market_data: MarketData, candle_index: int) -> None:
        """Process a single market data candle."""
        self.current_candle = market_data

        try:
            # Update strategy with new market data
            strategy_result = self.strategy.process_market_data(market_data)

            # Process any pending orders (from previous candles)
            self._execute_pending_orders(market_data)

            # Check for new signals
            signal_data = strategy_result.get('signal', {})
            signal_type = signal_data.get('signal_type')

            if signal_type and signal_type != SignalType.NO_SIGNAL:
                logger.info(f"Signal detected: {signal_type} at {market_data.timestamp} (Price: {market_data.close})")
                self._process_strategy_signal(strategy_result, market_data)
            elif candle_index % 50 == 0:  # Periodically log for debugging
                 indicators = strategy_result.get('indicators', {})
                 logger.debug(f"Candle {candle_index}: Price={market_data.close}, VWAP={indicators.get('vwap')}, Dev={indicators.get('price_deviation_pct')}%")

            # Update position PnL if we have an open position
            self._update_position_pnl(market_data)

            # Update state manager
            self.state_manager.update_current_candle(market_data)

        except Exception as e:
            logger.error(f"Error processing candle {candle_index}: {e}")
            # Log error but continue processing

    def _process_strategy_signal(self, strategy_result: Dict, market_data: MarketData) -> None:
        """Process trading signals from strategy."""
        signal = strategy_result.get('signal', {})
        signal_type = signal.get('signal_type')

        if signal_type == SignalType.ENTRY_LONG:
            self._process_entry_signal(signal, market_data)
        elif signal_type in [SignalType.EXIT_TARGET, SignalType.EXIT_STOP_LOSS, SignalType.EXIT_TIME]:
            self._process_exit_signal(signal, market_data)

    def _process_entry_signal(self, signal: Dict, market_data: MarketData) -> None:
        """Process entry signal for new position."""
        # Skip if we already have an open position
        if self.state_manager.has_open_position():
            logger.debug("Entry signal ignored - position already open")
            return

        try:
            # Extract signal parameters
            entry_price = Decimal(str(signal['entry_price']))
            stop_loss_price = Decimal(str(signal['stop_loss_price']))
            confidence = signal.get('confidence', 0.5)

            # Calculate optimal position size
            quantity, risk_amount, sizing_details = self.risk_manager.calculate_optimal_position_size(
                entry_price=entry_price,
                stop_loss_price=stop_loss_price,
                available_capital=self.state_manager.get_current_capital()
            )

            # Validate trade with risk manager
            approved, reason, risk_data = self.risk_manager.validate_new_trade(
                entry_price=entry_price,
                quantity=quantity,
                stop_loss_price=stop_loss_price,
                symbol=self.symbol
            )

            if not approved:
                logger.info(f"Entry signal rejected by risk manager: {reason}")
                return

            # Create and execute entry order
            entry_order = {
                'type': 'ENTRY',
                'symbol': self.symbol,
                'quantity': quantity,
                'price': entry_price,
                'stop_loss': stop_loss_price,
                'timestamp': market_data.timestamp,
                'signal_confidence': confidence,
                'risk_amount': risk_amount
            }

            # Execute order (will be filled at next candle)
            self._queue_order_for_execution(entry_order)

            logger.info(f"Entry order queued: {quantity} shares at {entry_price}, stop: {stop_loss_price}")

        except Exception as e:
            logger.error(f"Error processing entry signal: {e}")

    def _process_exit_signal(self, signal: Dict, market_data: MarketData) -> None:
        """Process exit signal for open position."""
        if not self.state_manager.has_open_position():
            logger.debug("Exit signal ignored - no open position")
            return

        try:
            # Get current position
            current_position = self.state_manager.get_current_position()

            # Create exit order
            exit_order = {
                'type': 'EXIT',
                'symbol': self.symbol,
                'quantity': current_position['quantity'],
                'price': Decimal(str(signal['exit_price'])),
                'reason': signal.get('reason', 'strategy_signal'),
                'timestamp': market_data.timestamp
            }

            # Execute exit order
            self._queue_order_for_execution(exit_order)

            logger.info(f"Exit order queued: {current_position['quantity']} shares at {signal['exit_price']}, reason: {signal.get('reason')}")

        except Exception as e:
            logger.error(f"Error processing exit signal: {e}")

    def _process_end_of_day_exits(self) -> None:
        """Force close any open positions at end of trading day."""
        if self.state_manager.has_open_position():
            logger.info("Force closing position at end of trading day")

            current_position = self.state_manager.get_current_position()
            last_price = self.current_candle.close if self.current_candle else current_position['entry_price']

            exit_order = {
                'type': 'EXIT',
                'symbol': self.symbol,
                'quantity': current_position['quantity'],
                'price': last_price,
                'reason': 'end_of_day',
                'timestamp': self.current_candle.timestamp if self.current_candle else datetime.now()
            }

            # Execute immediately (no queue for EOD)
            self._execute_order_immediately(exit_order)

    def _queue_order_for_execution(self, order: Dict) -> None:
        """Queue order for execution at next candle."""
        self.state_manager.queue_order(order)

    def _execute_pending_orders(self, market_data: MarketData) -> None:
        """Execute any orders queued from previous candles."""
        pending_orders = self.state_manager.get_pending_orders()

        for order in pending_orders:
            try:
                self._execute_order(order, market_data)
            except Exception as e:
                logger.error(f"Error executing order: {e}")

        # Clear processed orders
        self.state_manager.clear_pending_orders()

    def _execute_order(self, order: Dict, market_data: MarketData) -> None:
        """Execute a single order with realistic fill simulation."""
        # Use order executor for realistic fill
        execution_result = self.order_executor.execute_order(order, market_data)

        if execution_result['executed']:
            # Record trade execution
            trade_result = self._record_trade_execution(execution_result)

            # Update risk manager
            self.risk_manager.register_trade_execution(trade_result, trading_date=market_data.timestamp.date())

            # Update state manager
            self.state_manager.update_position(execution_result)

            # Track trade for analysis
            self.results['trades'].append(trade_result)

    def _execute_order_immediately(self, order: Dict) -> None:
        """Execute order immediately (for end-of-day exits)."""
        if not self.current_candle:
            logger.error("Cannot execute order - no current candle data")
            return

        self._execute_order(order, self.current_candle)

    def _record_trade_execution(self, execution_result: Dict) -> Dict:
        """Record trade execution for analysis and risk tracking."""
        return {
            'symbol': execution_result['symbol'],
            'type': execution_result['type'],
            'quantity': execution_result['quantity'],
            'price': float(execution_result['price']),
            'timestamp': execution_result['timestamp'].isoformat() if hasattr(execution_result['timestamp'], 'isoformat') else str(execution_result['timestamp']),
            'gross_amount': float(execution_result['gross_amount']),
            'costs': {k: float(v) if isinstance(v, Decimal) else v for k, v in execution_result['costs'].items()},
            'net_amount': float(execution_result['net_amount']),
            'reason': execution_result.get('reason', 'strategy_signal')
        }

    def _update_position_pnl(self, market_data: MarketData) -> None:
        """Update position P&L and check risk limits."""
        if not self.state_manager.has_open_position():
            return

        # Calculate current unrealized P&L
        unrealized_pnl = self.state_manager.calculate_unrealized_pnl(market_data.close)

        # Update risk manager with P&L
        self.risk_manager.update_pnl(
            realized_pnl_change=Decimal('0'),  # No realized change for open position
            unrealized_pnl_total=unrealized_pnl,
            trading_date=market_data.timestamp.date()
        )

    def _finalize_results(self) -> None:
        """Finalize backtest results and generate summary."""
        # Get final state
        final_state = self.state_manager.get_final_state()

        # Store final state in results
        self.results.update({
            'final_capital': final_state['final_capital'],
            'total_trades': len(self.results['trades']),
            'final_position': final_state.get('position'),
            'risk_summary': self.risk_manager.get_risk_status()
        })

        logger.info(f"Backtest finalized: {len(self.results['trades'])} trades executed")

    def _generate_performance_analysis(self) -> None:
        """Generate comprehensive performance analysis."""
        # Analyze all trades
        performance_metrics = self.performance_analyzer.analyze_trades(
            trades=self.results['trades'],
            daily_summaries=self.results['daily_summary'],
            initial_capital=self.initial_capital,
            final_capital=self.results['final_capital']
        )

        self.results['performance_metrics'] = performance_metrics

        logger.info("Performance analysis completed")

    def get_results_summary(self) -> Dict[str, Any]:
        """Get a concise summary of backtest results."""
        if not self.results.get('performance_metrics'):
            return {'error': 'Backtest not completed or failed'}

        metrics = self.results['performance_metrics']

        return {
            'backtest_period': f"{self.start_date} to {self.end_date}",
            'symbol': self.symbol,
            'initial_capital': float(self.initial_capital),
            'final_capital': self.results.get('final_capital', 0),
            'total_trades': self.results.get('total_trades', 0),
            'net_pnl': metrics.get('total_net_pnl', 0),
            'win_rate': metrics.get('win_rate', 0),
            'profit_factor': metrics.get('profit_factor', 0),
            'max_drawdown': metrics.get('max_drawdown', 0),
            'sharpe_ratio': metrics.get('sharpe_ratio', 0)
        }