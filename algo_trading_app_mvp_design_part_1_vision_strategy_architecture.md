# Algo Trading App – MVP Design Document (Part 1)

## 1. Purpose & Vision

### Purpose
Build a **learning-first, risk-controlled algo trading application** for retail traders. The MVP is **not profit-focused**; it is designed to:
- Understand market mechanics
- Learn algo execution & discipline
- Avoid overfitting and emotional trading

### Non-Goals (Explicitly Out of Scope)
- High-frequency trading (HFT)
- Machine learning / AI-based prediction
- Ultra-low latency systems
- Competing with institutional market makers

---

## 2. Core Principles

1. **Risk > Returns**: Capital protection is mandatory
2. **Simplicity**: One strategy, few parameters
3. **Transparency**: Every trade is explainable
4. **Automation with Guardrails**: Algo must shut itself down on rule violations
5. **Realism**: Brokerage, slippage, and latency included

---

## 3. MVP Scope

### Included
- Single intraday strategy (Mean Reversion)
- Backtesting engine
- Paper trading engine
- Limited live trading (optional, small capital)
- Trade logging & analytics

### Excluded
- Options trading
- Multiple strategies
- Portfolio optimization
- ML models

---

## 4. Target Users

- Retail traders with basic market knowledge
- Developers learning algo trading
- Users prioritizing discipline over speculation

---

## 5. Strategy Definition (MVP Strategy)

### Strategy Name
**Intraday VWAP Mean Reversion**

### Market
- Indian equities (NSE)
- Highly liquid stocks only

### Timeframe
- 5-minute candles

### Indicators
- VWAP
- Volume (simple moving average)

### Entry Rules
- Price <= VWAP − 1%
- Current volume >= 1.5 × average volume
- Time between 9:30 AM – 2:30 PM

### Exit Rules
- Target: VWAP
- Stop-loss: Entry − 0.5%
- Time-based exit: 3:20 PM

### Risk Rules (Hard Constraints)
- Risk per trade: 0.5% of total capital
- Max trades per day: 3
- Max daily loss: 1%
- If max loss hit → Algo disabled for the day

---

## 6. System Architecture

### High-Level Components

1. Market Data Service
2. Strategy Engine
3. Risk Manager
4. Execution Engine
5. Broker API Layer
6. Storage & Logging
7. Dashboard (UI)

---

## 7. Component Design

### 7.1 Market Data Service

**Responsibilities**
- Fetch historical OHLCV data
- Stream live market data (polling or websocket)
- Normalize data format

**Inputs**
- Stock symbols
- Timeframe

**Outputs**
- Candle data
- Volume data

---

### 7.2 Strategy Engine

**Responsibilities**
- Compute indicators (VWAP, volume SMA)
- Generate BUY / SELL / HOLD signals

**Constraints**
- Stateless per candle
- No learning or adaptation

---

### 7.3 Risk Manager (MOST CRITICAL)

**Responsibilities**
- Validate every trade request
- Enforce:
  - Position sizing
  - Daily loss limits
  - Max trades per day

**Failure Behavior**
- Reject trade
- Trigger system halt if limits breached

---

### 7.4 Execution Engine (LIVE & PAPER)

**Responsibilities**
- Convert approved signals into broker orders
- Track order lifecycle
- Handle failures safely
- Guarantee square-off

Execution logic must be **identical** for paper and live trading.

---

### 7.5 Broker API Layer

**Responsibilities**
- Authenticate with broker
- Place / modify / cancel orders
- Fetch order status

**Note**
- Abstracted to allow broker change later

---

