# Algo Trading MVP

**A learning-first, risk-controlled algorithmic trading application for retail traders**

## 🎯 Project Vision

This MVP is designed as a **learning tool**, not a profit-maximizing system. The primary goals are:
- Understanding market mechanics through systematic trading
- Learning algorithmic execution and maintaining discipline
- Avoiding overfitting and emotional trading decisions
- Building transferable fintech engineering skills

**⚠️ Capital Protection > Returns**: Risk management is the top priority.

---

## 📋 Quick Start

### Prerequisites
- Python 3.9+
- Node.js 18+
- PostgreSQL 14+ (production) or SQLite (development)
- Git

### Setup Instructions
*See [Setup Instructions](#setup-instructions) section below for detailed steps*

1. **Backend Setup** (FastAPI + Python)
2. **Frontend Setup** (Next.js + TypeScript)
3. **Database Setup** (PostgreSQL)
4. **UI Components** (shadcn/ui)

---

## 🏗️ Architecture Overview

### Core Strategy: Intraday VWAP Mean Reversion
- **Market**: Indian equities (NSE), highly liquid stocks only
- **Timeframe**: 5-minute candles
- **Entry**: Price ≤ VWAP - 1%, Volume ≥ 1.5x average, 9:30 AM - 2:30 PM
- **Exit**: Target at VWAP, Stop-loss at entry - 0.5%, Force close at 3:20 PM

### Risk Controls (Non-Negotiable)
- **Risk per trade**: 0.5% of total capital
- **Max trades/day**: 3
- **Max daily loss**: 1%
- **Auto-disable**: If max loss hit, algo disabled for the day

### System Components

```
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│   Market Data   │───▶│ Strategy Engine │───▶│ Risk Manager    │
│   Service       │    │                 │    │ (CRITICAL)      │
└─────────────────┘    └─────────────────┘    └─────────────────┘
                                                         │
┌─────────────────┐    ┌─────────────────┐    ┌─────────▼─────────┐
│   Dashboard     │◀───│ Execution       │◀───│ Approved Signals │
│   (UI)          │    │ Engine          │    │                  │
└─────────────────┘    └─────────────────┘    └─────────────────────┘
                                │
                       ┌────────▼────────┐
                       │ Broker API      │
                       │ Layer           │
                       └─────────────────┘
```

---

## 📁 Project Structure

```
algo-trading-mvp/
├── apps/                          # Application entry points
│   ├── backtest/                 # Backtesting application
│   ├── paper/                    # Paper trading application
│   ├── live/                     # Live trading application
│   └── dashboard/                # Web dashboard (Next.js)
├── core/                         # All trading logic lives here
│   ├── strategy/                 # VWAP Mean Reversion strategy
│   ├── indicators/               # VWAP, Volume SMA calculations
│   ├── risk/                     # Risk Manager (MOST CRITICAL)
│   ├── execution/                # Order lifecycle management
│   ├── broker/                   # Broker API abstraction layer
│   └── models/                   # Data models (Position, Order, Trade)
├── config/                       # Configuration management
├── data/                         # Historical market data storage
├── db/                          # Database schema and migrations
├── ui/                          # Frontend components (Next.js)
├── tests/                       # Comprehensive test suite
├── PROJECT_PLAN.md              # Sprint planning & roadmap
├── TASKS.md                     # Daily task tracking
├── HISTORY.md                   # Development decisions log
└── README.md                    # This file
```

**Core Rule**: Apps orchestrate. **All trading logic lives in core/**.

---

## 🛠️ Technology Stack

### Backend (Trading Logic)
- **FastAPI** - Async API framework for real-time data
- **Python 3.9+** - Financial calculations and trading libraries
- **SQLAlchemy** - ORM for database operations
- **pytest** - Testing framework with >90% coverage requirement

### Frontend (Dashboard)
- **Next.js 14+** - React framework with SSR
- **TypeScript** - Type safety for trading interfaces
- **shadcn/ui** - Consistent UI component library
- **Tailwind CSS** - Styling framework

### Database & Infrastructure
- **PostgreSQL** - Production database (ACID compliance)
- **SQLite** - Development database (rapid iteration)
- **Docker** - Containerization (optional)

---

## 🎯 Development Approach

### Sprint-Based Development (6 Sprints)
1. **Foundation** - Project setup, core models, market data
2. **Strategy Engine** - VWAP indicators, signal generation
3. **Risk Management** - Position sizing, kill switches (CRITICAL)
4. **Backtesting** - Historical simulation with costs
5. **Execution Engine** - Order management, broker integration
6. **Dashboard** - Real-time monitoring and controls

### Development Principles
- **Risk-First**: Risk Manager implemented and tested first
- **Test-Driven**: >90% test coverage for all trading logic
- **Paper Trading**: Validation required before live trading consideration
- **Documentation**: Every trading decision must be explainable

---

## 🔧 Setup Instructions

### 1. Backend Setup (FastAPI + Python)

#### Install Python Dependencies
```bash
# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install FastAPI and dependencies
pip install fastapi uvicorn sqlalchemy psycopg2-binary pandas numpy pytest
pip install python-multipart python-dotenv yfinance  # Market data
```

#### Setup Development Database
```bash
# Option 1: SQLite (Development)
# No setup needed - will create local file

# Option 2: PostgreSQL (Production-like)
# Install PostgreSQL locally or use Docker
docker run --name algo-trade-db -e POSTGRES_PASSWORD=password -d -p 5432:5432 postgres

# Create database
createdb algo_trade_dev
```

### 2. Frontend Setup (Next.js + TypeScript)

#### Create Next.js Project
```bash
# Navigate to ui directory
cd ui

# Create Next.js app with TypeScript
npx create-next-app@latest dashboard --typescript --tailwind --app-router --use-npm
cd dashboard

# Install additional dependencies
npm install @radix-ui/react-icons lucide-react class-variance-authority
npm install @types/node @types/react @types/react-dom
```

#### Setup shadcn/ui
```bash
# Initialize shadcn/ui
npx shadcn-ui@latest init

# Install commonly used components
npx shadcn-ui@latest add button card input table badge alert
npx shadcn-ui@latest add chart tooltip dialog sheet
```

### 3. Database Schema Setup

#### Create Database Schema
```bash
# Navigate back to project root
cd ../../

# Create initial migration (will be provided in next sprint)
# This will include tables for: positions, orders, trades, market_data
```

### 4. Development Environment

#### Environment Variables
Create `.env` file in project root:
```bash
# Database
DATABASE_URL=sqlite:///./data/algo_trade.db  # Development
# DATABASE_URL=postgresql://user:password@localhost/algo_trade_dev  # Production

# API Keys (for market data)
ALPHA_VANTAGE_API_KEY=your_key_here
YAHOO_FINANCE_ENABLED=true

# Risk Settings
MAX_POSITION_SIZE=0.005  # 0.5% of capital
MAX_DAILY_LOSS=0.01      # 1% daily loss limit
MAX_TRADES_PER_DAY=3

# Trading Hours (IST)
TRADING_START=09:30
TRADING_END=15:30
SQUARE_OFF_TIME=15:20
```

#### Start Development Servers
```bash
# Terminal 1: Backend API
cd apps/backtest  # or apps/paper
python -m uvicorn main:app --reload --port 8000

# Terminal 2: Frontend Dashboard
cd ui/dashboard
npm run dev
```

Access:
- **API Documentation**: http://localhost:8000/docs
- **Dashboard**: http://localhost:3000

---

## 🧪 Testing Strategy

### Test Requirements
- **Unit Tests**: All trading functions (indicators, strategy logic, risk rules)
- **Integration Tests**: Data flow between components
- **Backtesting Validation**: Historical strategy performance
- **Risk Compliance Tests**: Verify all risk constraints enforced

### Running Tests
```bash
# Backend tests
pytest tests/ -v --cov=core --cov-report=html

# Frontend tests
cd ui/dashboard && npm test
```

### Test Coverage Requirements
- **Trading Logic**: >90% coverage (non-negotiable)
- **Risk Management**: 100% coverage (all edge cases)
- **API Endpoints**: >85% coverage
- **UI Components**: >70% coverage

---

## 📊 Monitoring & Observability

### Logging Requirements
- **Trade Decisions**: Every entry/exit with reasoning
- **Risk Events**: Any risk rule triggers or violations
- **System Events**: Startup, shutdown, errors, kill switches
- **Performance**: Execution times, API latencies

### Key Metrics to Track
- **Risk Metrics**: Current position size, daily PnL, risk utilization
- **Performance**: Win rate, average win/loss, expectancy, drawdown
- **System Health**: API response times, data feed status, error rates
- **Compliance**: Risk rule adherence, successful backtests

---

## ⚠️ Important Warnings

### Risk Management
- **NEVER bypass Risk Manager** - All trades must be approved
- **NEVER exceed position limits** - 0.5% max per trade
- **NEVER trade without stop-loss** - Always define exit rules
- **NEVER ignore kill switches** - Respect automatic halts

### Development Guidelines
- **Test everything** - Especially edge cases and failure modes
- **Document decisions** - Update HISTORY.md with architectural changes
- **Validate with paper trading** - Before any live trading consideration
- **Maintain audit trails** - Every trade decision must be traceable

### Security Considerations
- **Never commit API keys** - Use environment variables only
- **Secure broker credentials** - Encrypt sensitive authentication data
- **Validate all inputs** - Prevent injection attacks on trading parameters
- **Monitor for anomalies** - Unusual trading patterns or performance

---

## 📖 Documentation

### For Developers
- **PROJECT_PLAN.md** - Sprint planning and roadmap
- **TASKS.md** - Daily task tracking and progress
- **HISTORY.md** - Architectural decisions and learnings
- **Design Documents** - Original vision and technical specifications

### For Users
- **Trading Strategy Guide** - VWAP Mean Reversion explanation
- **Risk Management Guide** - Understanding safety controls
- **Dashboard User Guide** - Using the monitoring interface
- **API Documentation** - Auto-generated FastAPI docs

---

## 🚀 Next Steps

### Immediate (Sprint 1)
1. Complete environment setup following instructions above
2. Verify all dependencies installed correctly
3. Create initial database schema
4. Implement core data models (Position, Order, Trade)
5. Setup basic market data fetching

### Sprint 2 Preview
- Implement VWAP and Volume SMA indicators
- Create strategy signal generation logic
- Build comprehensive testing framework
- Validate strategy logic with mock data

---

## 📞 Support & Contributing

### Getting Help
- Check existing documentation first (PROJECT_PLAN.md, TASKS.md)
- Review HISTORY.md for previous decisions and solutions
- Ensure all setup steps completed correctly

### Development Workflow
1. Update TASKS.md with current progress daily
2. Record architectural decisions in HISTORY.md
3. Maintain test coverage requirements
4. Follow risk-first development approach

---

## 📄 License

This project is for educational and learning purposes. Please ensure compliance with all applicable trading regulations in your jurisdiction.

**Disclaimer**: This software is for educational purposes only. Trading involves substantial risk of loss. Past performance does not guarantee future results. Always consult with financial professionals before trading with real money.

---

*Last Updated: 2025-12-30*
*Next Update: After Sprint 1 completion*