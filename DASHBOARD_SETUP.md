# Algo Trading Dashboard Setup Guide

## Overview

The algo trading system now has a complete dashboard and API backend implementation. This guide will help you set up and run the full system.

## System Architecture

```
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│   Next.js       │    │   FastAPI       │    │   Core Trading  │
│   Dashboard     │───▶│   Backend       │───▶│   Engine        │
│   (Port 3000)   │    │   (Port 8000/1) │    │   (SQLite/PG)   │
└─────────────────┘    └─────────────────┘    └─────────────────┘
```

## Quick Start (3 Terminal Setup)

### Terminal 1: Backend APIs
```bash
# Start both API servers
cd /Users/msiva/algo-trade
source alogenv/bin/activate
python start_apis.py

# Or start individually:
# python start_paper_api.py      # Paper Trading API (Port 8000)
# python start_backtest_api.py   # Backtesting API (Port 8001)
```

### Terminal 2: Dashboard
```bash
# Install dependencies (first time only)
cd ui/dashboard
npm install

# Start the dashboard
npm run dev
```

### Terminal 3: System Management
```bash
# Run tests
python run_tests.py all

# Initialize database with sample data
python core/database.py

# Monitor logs and manage system
```

## API Endpoints

### Paper Trading API (http://localhost:8000)
- **Health Check**: `GET /api/health`
- **Documentation**: http://localhost:8000/api/docs
- **Sessions**:
  - `POST /api/sessions/` - Create new trading session
  - `GET /api/sessions/` - List all sessions
  - `POST /api/sessions/{id}/start` - Start session
  - `POST /api/sessions/{id}/stop` - Stop session
- **Portfolio**: `GET /api/sessions/{id}/portfolio`
- **Positions**: `GET /api/sessions/{id}/positions`
- **Market Data**: `GET /api/market-data/{symbol}`
- **WebSocket**: `ws://localhost:8000/ws/portfolio/{session_id}`

### Backtesting API (http://localhost:8001)
- **Health Check**: `GET /api/health`
- **Documentation**: http://localhost:8001/api/docs
- **Strategies**: `GET /api/strategies/`
- **Backtests**:
  - `POST /api/backtests/` - Create new backtest
  - `GET /api/backtests/` - List all backtests
  - `GET /api/backtests/{id}/results` - Get results
- **Data Management**: `GET /api/data/symbols`
- **Optimization**: `POST /api/optimize/`

## Dashboard Features

### 1. Paper Trading Panel
- **Session Management**: Create, start, stop trading sessions
- **Real-time Monitoring**: Live portfolio updates via WebSocket
- **Strategy Configuration**: Choose from multiple strategies
- **Position Tracking**: View open positions and P&L

### 2. Backtesting Panel
- **Strategy Testing**: Run historical backtests
- **Performance Analysis**: View detailed results and metrics
- **Parameter Optimization**: Grid search optimization
- **Results Comparison**: Compare multiple strategy runs

### 3. Portfolio Summary
- **Real-time Values**: Live portfolio value and P&L
- **Position Details**: Open positions with current prices
- **Performance Metrics**: Win/loss ratios, returns

### 4. Market Data Widget
- **Live Price Charts**: Real-time price visualization
- **OHLCV Data**: Complete market data display
- **WebSocket Updates**: Live market data streaming

## Configuration

### Environment Variables
```bash
# Database Configuration
DATABASE_URL="sqlite:///./data/algo_trade.db"  # Default

# API Configuration
PAPER_TRADING_PORT=8000
BACKTESTING_PORT=8001
DASHBOARD_PORT=3000

# External APIs (if needed)
YAHOO_FINANCE_API_KEY=""
```

### Strategy Configuration
Available strategies:
- **VWAPMeanReversionStrategy**: Mean reversion using VWAP
- **SimpleMovingAverageStrategy**: MA crossover strategy
- **RSIStrategy**: RSI-based momentum strategy

## Troubleshooting

### Common Issues

1. **API Connection Failed**
   ```bash
   # Check if APIs are running
   curl http://localhost:8000/api/health
   curl http://localhost:8001/api/health
   ```

2. **Database Issues**
   ```bash
   # Reset database
   python core/database.py reset
   ```

3. **Port Already in Use**
   ```bash
   # Find and kill process
   lsof -i :8000
   kill -9 <PID>
   ```

4. **WebSocket Connection Issues**
   - Ensure CORS is configured correctly
   - Check firewall/network settings
   - Verify WebSocket support in browser

### Log Locations
- **API Logs**: Console output from start scripts
- **Database Logs**: SQLite database in `data/` directory
- **Frontend Logs**: Browser developer console

## Development

### Adding New Features

1. **New API Endpoint**:
   ```python
   # In apps/paper/main.py or apps/backtest/main.py
   @app.post("/api/new-endpoint")
   async def new_endpoint():
       return {"message": "Hello"}
   ```

2. **New Dashboard Component**:
   ```tsx
   // In ui/dashboard/components/trading/
   export function NewComponent() {
       return <div>New Feature</div>;
   }
   ```

3. **New Strategy**:
   ```python
   # In core/strategy/
   class NewStrategy(BaseStrategy):
       def generate_signals(self, data):
           # Strategy logic here
           pass
   ```

### Code Structure
```
algo-trade/
├── apps/                    # Application layers
│   ├── paper/              # Paper trading app
│   │   ├── main.py         # FastAPI server
│   │   └── ...
│   └── backtest/           # Backtesting app
│       ├── main.py         # FastAPI server
│       └── ...
├── core/                   # Core trading engine
│   ├── database.py         # Database management
│   ├── strategy/           # Trading strategies
│   ├── execution/          # Order execution
│   └── risk/              # Risk management
├── ui/dashboard/           # Next.js dashboard
│   ├── app/               # App router pages
│   ├── components/        # React components
│   └── lib/              # Utilities
├── start_paper_api.py     # Paper trading server launcher
├── start_backtest_api.py  # Backtesting server launcher
└── start_apis.py         # Combined server launcher
```

## Production Deployment

### Database
```bash
# Use PostgreSQL for production
export DATABASE_URL="postgresql://user:pass@host:port/dbname"
```

### Docker Setup
```dockerfile
# Example Dockerfile for API
FROM python:3.11-slim
COPY . /app
WORKDIR /app
RUN pip install -r requirements.txt
CMD ["python", "start_apis.py"]
```

### Load Balancer Configuration
- Use nginx or similar for production
- Enable SSL/TLS certificates
- Configure rate limiting

## Security Considerations

1. **API Authentication**: Implement JWT or API keys
2. **CORS**: Configure appropriate origins
3. **Input Validation**: Validate all user inputs
4. **Database**: Use connection pooling and prepared statements
5. **Secrets**: Use environment variables for sensitive data

## Performance Monitoring

### Key Metrics
- **API Response Times**: Monitor endpoint latency
- **WebSocket Connections**: Track connection counts
- **Database Performance**: Query execution times
- **Memory Usage**: Monitor for memory leaks

### Monitoring Tools
- **API**: Built-in FastAPI metrics
- **Database**: SQLAlchemy logging
- **Frontend**: Next.js analytics
- **System**: Use tools like htop, iostat

## Next Steps

1. **Authentication System**: Add user login/registration
2. **Advanced Charting**: Implement TradingView integration
3. **Risk Alerts**: Email/SMS notifications
4. **Mobile Support**: Responsive design improvements
5. **Advanced Analytics**: ML-powered insights

## Support

If you encounter issues:
1. Check the troubleshooting section
2. Review API documentation at `/api/docs`
3. Check browser developer console for frontend issues
4. Enable debug logging for detailed information