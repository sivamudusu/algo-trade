"""
FastAPI Backend for Backtesting System.

This module provides REST API endpoints for backtesting functionality
including strategy testing, performance analysis, and result management.

Key Features:
- Backtesting job management and execution
- Strategy parameter optimization
- Performance metrics and analysis
- Result comparison and visualization data
- Historical data management

API Structure:
- /api/backtests/: Backtest CRUD operations
- /api/strategies/: Strategy configuration and listing
- /api/results/: Backtest results and analysis
- /api/data/: Historical data management
- /api/optimize/: Parameter optimization endpoints
"""

import asyncio
import json
import logging
import pytz
from datetime import datetime, date
from typing import Dict, List, Optional, Any
from uuid import uuid4
from fastapi import FastAPI, HTTPException, BackgroundTasks, Depends, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, validator
from decimal import Decimal

from .backtest_engine import BacktestEngine
from core.strategy.signal_generator import SignalGenerator
from core.database import db_manager, get_db_session, init_database
from core.models.market_data import MarketData
from core.models.trading import Position, Trade
from sqlalchemy.orm import Session

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# FastAPI app initialization
app = FastAPI(
    title="Backtesting API",
    description="REST API for algorithmic trading strategy backtesting and analysis",
    version="1.0.0",
    docs_url="/api/docs",
    redoc_url="/api/redoc"
)

# CORS middleware for dashboard integration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],  # Next.js default
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global backtest management
active_backtests: Dict[str, BacktestEngine] = {}
backtest_results: Dict[str, Dict] = {}

# Pydantic Models

class StrategyConfig(BaseModel):
    """Strategy configuration model."""
    strategy_type: str = Field(description="Strategy class name")
    parameters: Dict[str, Any] = Field(default_factory=dict, description="Strategy parameters")
    lookback_period: int = Field(default=20, ge=1, le=100, description="Lookback period for indicators")

class BacktestConfig(BaseModel):
    """Backtesting configuration model."""
    name: str = Field(description="Backtest name")
    symbol: str = Field(default="RELIANCE.NS", description="Trading symbol")
    start_date: date = Field(description="Backtest start date")
    end_date: date = Field(description="Backtest end date")
    initial_capital: float = Field(default=100000, ge=1000, description="Initial capital")
    strategy_config: StrategyConfig = Field(description="Strategy configuration")
    commission_per_order: float = Field(default=20, ge=0, description="Commission per order")
    slippage_pct: float = Field(default=0.0005, ge=0, le=0.01, description="Slippage percentage")

    @validator('end_date')
    def end_date_after_start_date(cls, v, values):
        if 'start_date' in values and v <= values['start_date']:
            raise ValueError('End date must be after start date')
        return v

class BacktestResponse(BaseModel):
    """Backtesting job response model."""
    backtest_id: str
    name: str
    symbol: str
    start_date: date
    end_date: date
    initial_capital: float
    status: str  # pending, running, completed, failed
    created_at: datetime
    strategy_type: str
    total_return_pct: Optional[float] = None
    final_capital: Optional[float] = None
    error: Optional[str] = None

class BacktestResults(BaseModel):
    """Backtesting results model."""
    backtest_id: str
    name: str
    symbol: str
    period: str
    initial_capital: float
    final_capital: float
    total_return: float
    total_return_pct: float
    max_drawdown: float
    max_drawdown_pct: float
    total_trades: int
    winning_trades: int
    losing_trades: int
    win_rate: float
    avg_win: float
    avg_loss: float
    profit_factor: float
    sharpe_ratio: Optional[float]
    completed_at: datetime

class OptimizationRequest(BaseModel):
    """Parameter optimization request."""
    symbol: str
    start_date: date
    end_date: date
    strategy_type: str
    parameter_ranges: Dict[str, List[float]]  # parameter_name: [min, max, step]
    optimization_metric: str = Field(default="total_return_pct", description="Optimization target metric")

class SymbolData(BaseModel):
    """Symbol data information."""
    symbol: str
    available_from: datetime
    available_to: datetime
    total_records: int
    timeframes: List[str]

# API Routes

@app.on_event("startup")
async def startup_event():
    """Initialize database and services on startup."""
    try:
        init_database()
        logger.info("Backtesting API started successfully")
    except Exception as e:
        logger.error(f"Startup error: {e}")
        raise

@app.on_event("shutdown")
async def shutdown_event():
    """Cleanup on shutdown."""
    try:
        # Cancel any running backtests
        for backtest_id, engine in active_backtests.items():
            logger.info(f"Cancelling backtest on shutdown: {backtest_id}")

        logger.info("Backtesting API shutdown completed")
    except Exception as e:
        logger.error(f"Shutdown error: {e}")

@app.get("/api/health")
async def health_check():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "timestamp": datetime.utcnow(),
        "active_backtests": len(active_backtests),
        "completed_backtests": len(backtest_results)
    }

# Strategy Management

@app.get("/api/strategies/")
async def list_strategies():
    """List available trading strategies."""
    # In real implementation, this would dynamically discover strategy classes
    strategies = [
        {
            "name": "VWAPMeanReversionStrategy",
            "description": "Original mean reversion strategy using VWAP",
            "parameters": {
                "vwap_period": {"type": "int", "default": 20, "min": 5, "max": 50},
                "deviation_threshold": {"type": "float", "default": 0.012, "min": 0.005, "max": 0.05},
                "stop_loss_pct": {"type": "float", "default": 0.005, "min": 0.001, "max": 0.02}
            }
        },
        {
            "name": "ProfitOptimizedVWAPStrategy",
            "description": "Profit-optimized VWAP mean reversion strategy with RSI and time filtering (DATA-DRIVEN)",
            "parameters": {
                "vwap_buy_threshold": {"type": "float", "default": 0.3, "min": 0.1, "max": 1.0},
                "vwap_sell_threshold": {"type": "float", "default": 0.3, "min": 0.1, "max": 1.0},
                "volume_multiplier": {"type": "float", "default": 1.3, "min": 1.0, "max": 3.0},
                "rsi_oversold": {"type": "float", "default": 33.16, "min": 20, "max": 40},
                "rsi_overbought": {"type": "float", "default": 66.85, "min": 60, "max": 80},
                "profit_target_pct": {"type": "float", "default": 0.8, "min": 0.3, "max": 2.0},
                "stop_loss_pct": {"type": "float", "default": 0.4, "min": 0.1, "max": 1.0},
                "max_holding_periods": {"type": "int", "default": 10, "min": 5, "max": 20}
            }
        },
        {
            "name": "SimpleMovingAverageStrategy",
            "description": "Simple moving average crossover strategy",
            "parameters": {
                "short_window": {"type": "int", "default": 10, "min": 5, "max": 30},
                "long_window": {"type": "int", "default": 20, "min": 15, "max": 50}
            }
        },
        {
            "name": "RSIStrategy",
            "description": "RSI-based momentum strategy",
            "parameters": {
                "rsi_period": {"type": "int", "default": 14, "min": 5, "max": 30},
                "oversold_threshold": {"type": "float", "default": 30, "min": 20, "max": 35},
                "overbought_threshold": {"type": "float", "default": 70, "min": 65, "max": 80}
            }
        }
    ]
    return strategies

@app.get("/api/strategies/{strategy_name}")
async def get_strategy_details(strategy_name: str):
    """Get detailed information about a specific strategy."""
    strategies = await list_strategies()
    strategy = next((s for s in strategies if s["name"] == strategy_name), None)

    if not strategy:
        raise HTTPException(status_code=404, detail="Strategy not found")

    return strategy

# Backtesting Management

@app.post("/api/backtests/", response_model=BacktestResponse)
async def create_backtest(config: BacktestConfig, background_tasks: BackgroundTasks):
    """Create and start a new backtest."""
    try:
        backtest_id = str(uuid4())

        # Validate data availability
        with db_manager.get_session() as db:
            data_count = (
                db.query(MarketData)
                .filter(MarketData.symbol == config.symbol)
                .filter(MarketData.timestamp >= datetime.combine(config.start_date, datetime.min.time()))
                .filter(MarketData.timestamp <= datetime.combine(config.end_date, datetime.max.time()))
                .count()
            )

        if data_count == 0:
            raise HTTPException(
                status_code=400,
                detail=f"No market data available for {config.symbol} in the specified date range"
            )

        # Create backtest engine with strategy selection
        from core.strategy.vwap_mean_reversion import VWAPMeanReversionStrategy
        from core.strategy.profit_optimized_vwap_strategy import ProfitOptimizedVWAPStrategy, ProfitOptimizedConfig

        strategy = None
        if config.strategy_config.strategy_type == "VWAPMeanReversionStrategy":
            strategy = VWAPMeanReversionStrategy()
        elif config.strategy_config.strategy_type == "ProfitOptimizedVWAPStrategy":
            # Create config with parameters from request
            strategy_config = ProfitOptimizedConfig()
            params = config.strategy_config.parameters

            # Update config with provided parameters
            if 'vwap_buy_threshold' in params:
                strategy_config.vwap_buy_threshold = float(params['vwap_buy_threshold'])
            if 'vwap_sell_threshold' in params:
                strategy_config.vwap_sell_threshold = float(params['vwap_sell_threshold'])
            if 'volume_multiplier' in params:
                strategy_config.volume_multiplier = float(params['volume_multiplier'])
            if 'rsi_oversold' in params:
                strategy_config.rsi_oversold = float(params['rsi_oversold'])
            if 'rsi_overbought' in params:
                strategy_config.rsi_overbought = float(params['rsi_overbought'])
            if 'profit_target_pct' in params:
                strategy_config.profit_target_pct = float(params['profit_target_pct'])
            if 'stop_loss_pct' in params:
                strategy_config.stop_loss_pct = float(params['stop_loss_pct'])
            if 'max_holding_periods' in params:
                strategy_config.max_holding_periods = int(params['max_holding_periods'])

            strategy = ProfitOptimizedVWAPStrategy(config=strategy_config)
        else:
            # Default to profit-optimized strategy
            strategy = ProfitOptimizedVWAPStrategy()

        engine = BacktestEngine(
            strategy=strategy,
            symbol=config.symbol,
            start_date=config.start_date.isoformat(),
            end_date=config.end_date.isoformat(),
            initial_capital=Decimal(str(config.initial_capital)),
            costs_config={
                'commission_per_order': config.commission_per_order,
                'slippage_pct': config.slippage_pct
            }
        )

        active_backtests[backtest_id] = engine

        # Start backtest in background
        background_tasks.add_task(run_backtest, backtest_id, engine, config)

        logger.info(f"Created backtest: {backtest_id} for {config.symbol}")

        return BacktestResponse(
            backtest_id=backtest_id,
            name=config.name,
            symbol=config.symbol,
            start_date=config.start_date,
            end_date=config.end_date,
            initial_capital=config.initial_capital,
            status="pending",
            created_at=datetime.utcnow(),
            strategy_type=config.strategy_config.strategy_type
        )

    except Exception as e:
        logger.error(f"Error creating backtest: {e}")
        raise HTTPException(status_code=500, detail=str(e))

async def run_backtest(backtest_id: str, engine: BacktestEngine, config: BacktestConfig):
    """Run backtest in background."""
    try:
        logger.info(f"Starting backtest execution: {backtest_id}")

        # Update status
        if backtest_id in backtest_results:
            backtest_results[backtest_id]["status"] = "running"

        # Run the backtest
        results = engine.run_backtest()

        # Performance metrics are already calculated in engine.run_backtest()
        performance_metrics = results.get('performance_metrics', {})

        # Store results
        backtest_results[backtest_id] = {
            "backtest_id": backtest_id,
            "name": config.name,
            "symbol": config.symbol,
            "period": f"{config.start_date} to {config.end_date}",
            "initial_capital": config.initial_capital,
            "results": results,
            "performance_metrics": performance_metrics,
            "status": "completed",
            "completed_at": datetime.now(pytz.timezone('Asia/Kolkata'))
        }

        logger.info(f"Completed backtest: {backtest_id}")

    except Exception as e:
        logger.error(f"Error running backtest {backtest_id}: {e}")
        backtest_results[backtest_id] = {
            "backtest_id": backtest_id,
            "name": config.name,
            "status": "failed",
            "error": str(e),
            "completed_at": datetime.utcnow()
        }

    finally:
        # Remove from active backtests
        if backtest_id in active_backtests:
            del active_backtests[backtest_id]

@app.get("/api/backtests/", response_model=List[BacktestResponse])
async def list_backtests():
    """List all backtests."""
    backtests = []

    # Add active backtests
    for backtest_id, engine in active_backtests.items():
        backtests.append({
            "backtest_id": backtest_id,
            "name": "Active Backtest",
            "symbol": engine.symbol,
            "start_date": datetime.strptime(engine.start_date, "%Y-%m-%d").date() if isinstance(engine.start_date, str) else engine.start_date,
            "end_date": datetime.strptime(engine.end_date, "%Y-%m-%d").date() if isinstance(engine.end_date, str) else engine.end_date,
            "initial_capital": float(engine.initial_capital),
            "status": "running",
            "created_at": datetime.utcnow(),
            "strategy_type": engine.strategy_config.get("strategy_type", "VWAPMeanReversionStrategy")
        })

    # Add completed backtests
    for backtest_id, result in backtest_results.items():
        # Try to parse period string "YYYY-MM-DD to YYYY-MM-DD"
        start_date = datetime.now().date()
        end_date = datetime.now().date()
        period = result.get("period", "")
        if " to " in period:
            try:
                parts = period.split(" to ")
                start_date = datetime.strptime(parts[0], "%Y-%m-%d").date()
                end_date = datetime.strptime(parts[1], "%Y-%m-%d").date()
            except:
                pass

        metrics = result.get("performance_metrics", {})
        tr_pct = metrics.get("total_return_pct")
        if tr_pct is None and "total_return" in metrics:
            tr_pct = metrics["total_return"] * 100

        backtests.append({
            "backtest_id": backtest_id,
            "name": result.get("name", "Completed Backtest"),
            "symbol": result.get("symbol", "Unknown"),
            "start_date": start_date,
            "end_date": end_date,
            "initial_capital": float(result.get("initial_capital", 0)),
            "status": result.get("status", "completed"),
            "created_at": result.get("completed_at", datetime.utcnow()),
            "strategy_type": result.get("results", {}).get("strategy_config", {}).get("strategy_type", "VWAPMeanReversionStrategy"),
            "total_return_pct": tr_pct,
            "final_capital": metrics.get("final_capital"),
            "error": result.get("error")
        })

    return backtests

@app.get("/api/backtests/{backtest_id}/status")
async def get_backtest_status(backtest_id: str):
    """Get backtest status and progress."""
    if backtest_id in active_backtests:
        return {
            "backtest_id": backtest_id,
            "status": "running",
            "progress": "In progress...",
            "timestamp": datetime.utcnow()
        }
    elif backtest_id in backtest_results:
        result = backtest_results[backtest_id]
        return {
            "backtest_id": backtest_id,
            "status": result.get("status", "completed"),
            "progress": "Complete" if result.get("status") == "completed" else "Failed",
            "timestamp": result.get("completed_at", datetime.utcnow())
        }
    else:
        raise HTTPException(status_code=404, detail="Backtest not found")

@app.delete("/api/backtests/{backtest_id}")
async def cancel_backtest(backtest_id: str):
    """Cancel a running backtest."""
    if backtest_id in active_backtests:
        del active_backtests[backtest_id]
        logger.info(f"Cancelled backtest: {backtest_id}")
        return {"status": "cancelled", "backtest_id": backtest_id}
    elif backtest_id in backtest_results:
        del backtest_results[backtest_id]
        logger.info(f"Deleted backtest result: {backtest_id}")
        return {"status": "deleted", "backtest_id": backtest_id}
    else:
        raise HTTPException(status_code=404, detail="Backtest not found")

# Results Management

@app.get("/api/backtests/{backtest_id}/results")
async def get_backtest_results(backtest_id: str):
    """Get detailed backtest results."""
    if backtest_id in backtest_results:
        result = backtest_results[backtest_id]

        if result.get("status") == "completed":
            # Format results for API response
            results = result["results"]
            metrics = result["performance_metrics"]
            
            # Ensure percentage metrics are available
            tr_pct = metrics.get("total_return_pct")
            if tr_pct is None and "total_return" in metrics:
                tr_pct = metrics["total_return"] * 100
                
            mdd_pct = metrics.get("max_drawdown_pct")
            if mdd_pct is None and "max_drawdown" in metrics:
                mdd_pct = metrics["max_drawdown"] * 100

            return BacktestResults(
                backtest_id=backtest_id,
                name=result["name"],
                symbol=result["symbol"],
                period=result["period"],
                initial_capital=result["initial_capital"],
                final_capital=metrics.get("final_capital", 0),
                total_return=metrics.get("total_return", 0),
                total_return_pct=tr_pct if tr_pct is not None else 0,
                max_drawdown=metrics.get("max_drawdown", 0),
                max_drawdown_pct=mdd_pct if mdd_pct is not None else 0,
                total_trades=metrics.get("total_trades", 0),
                winning_trades=metrics.get("winning_trades", 0),
                losing_trades=metrics.get("losing_trades", 0),
                win_rate=metrics.get("win_rate", 0),
                avg_win=metrics.get("avg_win", 0),
                avg_loss=metrics.get("avg_loss", 0),
                profit_factor=metrics.get("profit_factor", 0),
                sharpe_ratio=metrics.get("sharpe_ratio"),
                completed_at=result["completed_at"]
            )
        else:
            return {"error": f"Backtest status: {result.get('status', 'unknown')}", "details": result.get('error')}
    else:
        raise HTTPException(status_code=404, detail="Backtest results not found")

@app.get("/api/backtests/{backtest_id}/trades")
async def get_backtest_trades(backtest_id: str, limit: int = Query(100, le=1000)):
    """Get trade history from backtest."""
    if backtest_id not in backtest_results:
        raise HTTPException(status_code=404, detail="Backtest not found")

    result = backtest_results[backtest_id]
    if result.get("status") != "completed":
        raise HTTPException(status_code=400, detail="Backtest not completed")

    # In real implementation, would query trades from database
    # For now, return sample structure
    trades = result.get("results", {}).get("trades", [])

    return {
        "backtest_id": backtest_id,
        "total_trades": len(trades),
        "trades": trades[:limit]
    }

# Data Management

@app.get("/api/data/symbols", response_model=List[SymbolData])
async def list_available_symbols(db: Session = Depends(get_db_session)):
    """List all available symbols with data ranges."""
    try:
        # Query unique symbols and their data ranges
        from sqlalchemy import func

        symbol_data = (
            db.query(
                MarketData.symbol,
                func.min(MarketData.timestamp).label('min_date'),
                func.max(MarketData.timestamp).label('max_date'),
                func.count(MarketData.id).label('record_count')
            )
            .group_by(MarketData.symbol)
            .all()
        )

        result = []
        for data in symbol_data:
            # Get available timeframes for this symbol
            timeframes = (
                db.query(MarketData.timeframe.distinct())
                .filter(MarketData.symbol == data.symbol)
                .all()
            )

            result.append(SymbolData(
                symbol=data.symbol,
                available_from=data.min_date,
                available_to=data.max_date,
                total_records=data.record_count,
                timeframes=[tf[0] for tf in timeframes]
            ))

        return result

    except Exception as e:
        logger.error(f"Error listing symbols: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/data/{symbol}/range")
async def get_symbol_date_range(symbol: str, db: Session = Depends(get_db_session)):
    """Get available date range for a symbol."""
    try:
        from sqlalchemy import func

        date_range = (
            db.query(
                func.min(MarketData.timestamp).label('start'),
                func.max(MarketData.timestamp).label('end'),
                func.count(MarketData.id).label('total')
            )
            .filter(MarketData.symbol == symbol)
            .first()
        )

        if not date_range or not date_range.start:
            raise HTTPException(status_code=404, detail=f"No data found for symbol {symbol}")

        return {
            "symbol": symbol,
            "start_date": date_range.start.date(),
            "end_date": date_range.end.date(),
            "total_records": date_range.total,
            "days_available": (date_range.end.date() - date_range.start.date()).days
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting date range for {symbol}: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# Parameter Optimization

@app.post("/api/optimize/")
async def optimize_strategy_parameters(request: OptimizationRequest, background_tasks: BackgroundTasks):
    """Start parameter optimization for a strategy."""
    try:
        optimization_id = str(uuid4())

        # Validate inputs
        if not request.parameter_ranges:
            raise HTTPException(status_code=400, detail="No parameter ranges provided")

        # Start optimization in background
        background_tasks.add_task(run_optimization, optimization_id, request)

        return {
            "optimization_id": optimization_id,
            "status": "started",
            "symbol": request.symbol,
            "strategy_type": request.strategy_type,
            "parameter_count": len(request.parameter_ranges),
            "started_at": datetime.utcnow()
        }

    except Exception as e:
        logger.error(f"Error starting optimization: {e}")
        raise HTTPException(status_code=500, detail=str(e))

async def run_optimization(optimization_id: str, request: OptimizationRequest):
    """Run parameter optimization in background."""
    try:
        logger.info(f"Starting parameter optimization: {optimization_id}")

        # This would implement grid search or other optimization algorithm
        # For now, just simulate the process

        best_params = {}
        best_result = 0

        # Simulate optimization iterations
        for param_name, param_range in request.parameter_ranges.items():
            # Generate parameter values
            min_val, max_val, step = param_range
            values = [min_val + i * step for i in range(int((max_val - min_val) / step) + 1)]

            for value in values:
                # Run backtest with these parameters (simplified)
                test_params = {param_name: value}

                # Store best result
                if value > best_result:  # Simplified optimization
                    best_result = value
                    best_params = test_params.copy()

        # Store optimization results
        backtest_results[f"opt_{optimization_id}"] = {
            "optimization_id": optimization_id,
            "status": "completed",
            "best_parameters": best_params,
            "best_metric_value": best_result,
            "metric_name": request.optimization_metric,
            "completed_at": datetime.utcnow()
        }

        logger.info(f"Completed optimization: {optimization_id}")

    except Exception as e:
        logger.error(f"Error in optimization {optimization_id}: {e}")
        backtest_results[f"opt_{optimization_id}"] = {
            "optimization_id": optimization_id,
            "status": "failed",
            "error": str(e),
            "completed_at": datetime.utcnow()
        }

@app.get("/api/optimize/{optimization_id}/status")
async def get_optimization_status(optimization_id: str):
    """Get optimization status and results."""
    result_key = f"opt_{optimization_id}"

    if result_key in backtest_results:
        return backtest_results[result_key]
    else:
        raise HTTPException(status_code=404, detail="Optimization not found")

# Error handlers

@app.exception_handler(HTTPException)
async def http_exception_handler(request, exc):
    """Custom HTTP exception handler."""
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": exc.detail, "timestamp": datetime.utcnow().isoformat()}
    )

@app.exception_handler(Exception)
async def general_exception_handler(request, exc):
    """General exception handler."""
    logger.error(f"Unhandled exception: {exc}")
    return JSONResponse(
        status_code=500,
        content={"error": "Internal server error", "timestamp": datetime.utcnow().isoformat()}
    )

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8001,
        reload=True,
        log_level="info"
    )