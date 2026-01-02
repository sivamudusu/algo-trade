"""
FastAPI Backend for Paper Trading System.

This module provides REST API endpoints for the paper trading functionality
including session management, portfolio tracking, and real-time updates.

Key Features:
- Paper trading session management
- Real-time portfolio tracking via WebSocket
- Market data streaming
- Trading signal monitoring
- Risk management integration

API Structure:
- /api/sessions/: Session CRUD operations
- /api/portfolio/: Portfolio data and metrics
- /api/positions/: Position management
- /api/market-data/: Market data endpoints
- /ws/portfolio: Real-time portfolio WebSocket
- /ws/market-data: Real-time market data WebSocket
"""

import asyncio
import json
import logging
from datetime import datetime
from typing import Dict, List, Optional, Any

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect, Depends, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from .paper_trading_session import PaperTradingSession, run_quick_paper_test
from .paper_trading_engine import PaperTradingEngine
from .realtime_portfolio_tracker import RealTimePortfolioTracker
from core.database import get_db_session, init_database
from core.models.trading import Position, Order
from core.models.market_data import MarketData
from sqlalchemy.orm import Session

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# FastAPI app initialization
app = FastAPI(
    title="Paper Trading API",
    description="REST API for paper trading simulation and portfolio management",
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

# Global session management
active_sessions: Dict[str, PaperTradingSession] = {}
websocket_connections: List[WebSocket] = []

# Pydantic Models
class SessionConfig(BaseModel):
    symbol: str = Field(default="RELIANCE.NS", description="Trading symbol")
    initial_capital: float = Field(default=100000, ge=1000, description="Initial capital")
    strategy_type: str = Field(default="VWAPMeanReversionStrategy", description="Strategy type")
    session_name: Optional[str] = Field(default=None, description="Session name")
    duration_minutes: Optional[int] = Field(default=None, ge=1, le=480, description="Session duration in minutes")
    market_data_interval: int = Field(default=5, ge=1, le=60, description="Market data update interval")

class SessionResponse(BaseModel):
    session_id: str
    session_name: str
    symbol: str
    initial_capital: float
    strategy_type: str
    is_running: bool
    created_at: datetime

class PortfolioSummary(BaseModel):
    session_name: str
    total_value: float
    total_pnl: float
    total_pnl_pct: float
    cash_balance: float
    open_positions: int
    total_trades: int
    updated_at: datetime

class PositionResponse(BaseModel):
    id: int
    symbol: str
    side: str
    quantity: int
    entry_price: float
    current_price: Optional[float]
    unrealized_pnl: Optional[float]
    stop_loss_price: Optional[float]
    target_price: Optional[float]
    strategy_name: str
    opened_at: datetime

# API Routes

@app.on_event("startup")
async def startup_event():
    """Initialize database and services on startup."""
    try:
        init_database()
        logger.info("Paper Trading API started successfully")
    except Exception as e:
        logger.error(f"Startup error: {e}")
        raise

@app.on_event("shutdown")
async def shutdown_event():
    """Cleanup on shutdown."""
    try:
        # Stop all active sessions
        for session_id, session in active_sessions.items():
            if session.is_running:
                session.stop()
                logger.info(f"Stopped session on shutdown: {session_id}")

        # Close WebSocket connections
        for websocket in websocket_connections:
            await websocket.close()

        logger.info("Paper Trading API shutdown completed")
    except Exception as e:
        logger.error(f"Shutdown error: {e}")

@app.get("/api/health")
async def health_check():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "timestamp": datetime.utcnow(),
        "active_sessions": len(active_sessions),
        "websocket_connections": len(websocket_connections)
    }

# Session Management Endpoints

@app.post("/api/sessions/", response_model=SessionResponse)
async def create_session(config: SessionConfig):
    """Create a new paper trading session."""
    try:
        session = PaperTradingSession(
            symbol=config.symbol,
            initial_capital=config.initial_capital,
            strategy_type=config.strategy_type,
            session_name=config.session_name
        )

        session_id = session.session_name
        active_sessions[session_id] = session

        logger.info(f"Created session: {session_id}")

        return SessionResponse(
            session_id=session_id,
            session_name=session.session_name,
            symbol=session.symbol,
            initial_capital=float(session.initial_capital),
            strategy_type=session.strategy_type,
            is_running=False,
            created_at=datetime.utcnow()
        )
    except Exception as e:
        logger.error(f"Error creating session: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/sessions/{session_id}/start")
async def start_session(session_id: str, duration_minutes: Optional[int] = None):
    """Start a paper trading session."""
    if session_id not in active_sessions:
        raise HTTPException(status_code=404, detail="Session not found")

    try:
        session = active_sessions[session_id]
        success = session.start(duration_minutes=duration_minutes)

        if success:
            logger.info(f"Started session: {session_id}")
            return {"status": "started", "session_id": session_id}
        else:
            raise HTTPException(status_code=500, detail="Failed to start session")
    except Exception as e:
        logger.error(f"Error starting session {session_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/sessions/{session_id}/stop")
async def stop_session(session_id: str):
    """Stop a paper trading session."""
    if session_id not in active_sessions:
        raise HTTPException(status_code=404, detail="Session not found")

    try:
        session = active_sessions[session_id]
        summary = session.stop()

        logger.info(f"Stopped session: {session_id}")
        return {"status": "stopped", "session_id": session_id, "summary": summary}
    except Exception as e:
        logger.error(f"Error stopping session {session_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/sessions/", response_model=List[SessionResponse])
async def list_sessions():
    """List all active sessions."""
    sessions = []
    for session_id, session in active_sessions.items():
        sessions.append(SessionResponse(
            session_id=session_id,
            session_name=session.session_name,
            symbol=session.symbol,
            initial_capital=float(session.initial_capital),
            strategy_type=session.strategy_type,
            is_running=session.is_running,
            created_at=datetime.utcnow()  # Would be better to store actual creation time
        ))
    return sessions

@app.get("/api/sessions/{session_id}/status")
async def get_session_status(session_id: str):
    """Get session status and metrics."""
    if session_id not in active_sessions:
        raise HTTPException(status_code=404, detail="Session not found")

    try:
        session = active_sessions[session_id]
        status = session.get_status()
        return status
    except Exception as e:
        logger.error(f"Error getting session status {session_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.delete("/api/sessions/{session_id}")
async def delete_session(session_id: str):
    """Delete a session."""
    if session_id not in active_sessions:
        raise HTTPException(status_code=404, detail="Session not found")

    try:
        session = active_sessions[session_id]
        if session.is_running:
            session.stop()

        del active_sessions[session_id]
        logger.info(f"Deleted session: {session_id}")
        return {"status": "deleted", "session_id": session_id}
    except Exception as e:
        logger.error(f"Error deleting session {session_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# Portfolio Management Endpoints

@app.get("/api/sessions/{session_id}/portfolio", response_model=PortfolioSummary)
async def get_portfolio_summary(session_id: str):
    """Get portfolio summary for a session."""
    if session_id not in active_sessions:
        raise HTTPException(status_code=404, detail="Session not found")

    try:
        session = active_sessions[session_id]
        performance = session.get_performance()

        return PortfolioSummary(
            session_name=session.session_name,
            total_value=performance.get("total_portfolio_value", 0),
            total_pnl=performance.get("total_pnl", 0),
            total_pnl_pct=performance.get("total_pnl_pct", 0),
            cash_balance=performance.get("cash_balance", 0),
            open_positions=performance.get("open_positions", 0),
            total_trades=performance.get("total_trades", 0),
            updated_at=datetime.utcnow()
        )
    except Exception as e:
        logger.error(f"Error getting portfolio summary {session_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/sessions/{session_id}/positions", response_model=List[PositionResponse])
async def get_positions(session_id: str, db: Session = Depends(get_db_session)):
    """Get open positions for a session."""
    if session_id not in active_sessions:
        raise HTTPException(status_code=404, detail="Session not found")

    try:
        # Query positions from database (would need session-specific filtering)
        positions = db.query(Position).filter(Position.closed_at.is_(None)).all()

        result = []
        for pos in positions:
            result.append(PositionResponse(
                id=pos.id,
                symbol=pos.symbol,
                side=pos.side,
                quantity=pos.quantity,
                entry_price=float(pos.entry_price),
                current_price=float(pos.current_price) if pos.current_price else None,
                unrealized_pnl=float(pos.unrealized_pnl) if pos.unrealized_pnl else None,
                stop_loss_price=float(pos.stop_loss_price) if pos.stop_loss_price else None,
                target_price=float(pos.target_price) if pos.target_price else None,
                strategy_name=pos.strategy_name,
                opened_at=pos.opened_at
            ))

        return result
    except Exception as e:
        logger.error(f"Error getting positions {session_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# Market Data Endpoints

@app.get("/api/market-data/{symbol}")
async def get_market_data(symbol: str, timeframe: str = "5m", limit: int = 100, db: Session = Depends(get_db_session)):
    """Get historical market data for a symbol."""
    try:
        market_data = (
            db.query(MarketData)
            .filter(MarketData.symbol == symbol)
            .filter(MarketData.timeframe == timeframe)
            .order_by(MarketData.timestamp.desc())
            .limit(limit)
            .all()
        )

        return [
            {
                "timestamp": data.timestamp,
                "symbol": data.symbol,
                "timeframe": data.timeframe,
                "open": float(data.open),
                "high": float(data.high),
                "low": float(data.low),
                "close": float(data.close),
                "volume": data.volume
            }
            for data in market_data
        ]
    except Exception as e:
        logger.error(f"Error getting market data for {symbol}: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# Quick Test Endpoint

@app.post("/api/quick-test")
async def run_quick_test(
    symbol: str = "RELIANCE.NS",
    duration_minutes: int = 2,
    initial_capital: float = 50000
):
    """Run a quick paper trading test."""
    try:
        result = run_quick_paper_test(
            symbol=symbol,
            duration_minutes=duration_minutes,
            initial_capital=initial_capital
        )
        return result
    except Exception as e:
        logger.error(f"Error running quick test: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# WebSocket Endpoints

@app.websocket("/ws/portfolio/{session_id}")
async def websocket_portfolio(websocket: WebSocket, session_id: str):
    """WebSocket for real-time portfolio updates."""
    await websocket.accept()
    websocket_connections.append(websocket)

    try:
        if session_id not in active_sessions:
            await websocket.send_text(json.dumps({"error": "Session not found"}))
            return

        session = active_sessions[session_id]

        while True:
            try:
                # Get current portfolio status
                if session.is_running:
                    performance = session.get_performance()
                    await websocket.send_text(json.dumps({
                        "type": "portfolio_update",
                        "session_id": session_id,
                        "data": performance,
                        "timestamp": datetime.utcnow().isoformat()
                    }))

                # Wait before next update
                await asyncio.sleep(5)  # Update every 5 seconds

            except WebSocketDisconnect:
                break
            except Exception as e:
                logger.error(f"WebSocket portfolio error: {e}")
                await websocket.send_text(json.dumps({"error": str(e)}))
                break

    finally:
        if websocket in websocket_connections:
            websocket_connections.remove(websocket)

@app.websocket("/ws/market-data/{symbol}")
async def websocket_market_data(websocket: WebSocket, symbol: str):
    """WebSocket for real-time market data updates."""
    await websocket.accept()
    websocket_connections.append(websocket)

    try:
        while True:
            try:
                # In real implementation, this would stream live market data
                # For now, send periodic updates from database
                from core.database import db_manager
                with db_manager.get_session() as db:
                    latest_data = (
                        db.query(MarketData)
                        .filter(MarketData.symbol == symbol)
                        .order_by(MarketData.timestamp.desc())
                        .first()
                    )

                    if latest_data:
                        await websocket.send_text(json.dumps({
                            "type": "market_data_update",
                            "symbol": symbol,
                            "data": {
                                "timestamp": latest_data.timestamp.isoformat(),
                                "open": float(latest_data.open),
                                "high": float(latest_data.high),
                                "low": float(latest_data.low),
                                "close": float(latest_data.close),
                                "volume": latest_data.volume
                            }
                        }))

                # Wait before next update
                await asyncio.sleep(10)  # Update every 10 seconds

            except WebSocketDisconnect:
                break
            except Exception as e:
                logger.error(f"WebSocket market data error: {e}")
                await websocket.send_text(json.dumps({"error": str(e)}))
                break

    finally:
        if websocket in websocket_connections:
            websocket_connections.remove(websocket)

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
        port=8000,
        reload=True,
        log_level="info"
    )