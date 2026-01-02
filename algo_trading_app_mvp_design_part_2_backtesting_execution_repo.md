# Algo Trading App – MVP Design Document (Part 2)

## 8. Backtesting Engine Design

### 8.1 Objectives

The backtesting engine must:
- Simulate **realistic intraday execution**
- Enforce **all risk rules exactly as live trading**
- Produce **honest performance metrics** (after costs)
- Avoid look-ahead bias and overfitting

Profitability is secondary; **behavioral correctness** is primary.

---

### 8.2 Core Assumptions

- Candle-based execution (5-minute candles)
- Orders are executed at **next candle open** (conservative assumption)
- Market orders only
- Fixed slippage per trade
- Fixed brokerage & statutory charges

---

### 8.3 Backtest Inputs

#### Market Data
- Symbol
- Timestamp
- Open, High, Low, Close
- Volume

#### Strategy Parameters
- VWAP window (intraday)
- Volume SMA period
- Entry deviation (default: 1%)
- Stop-loss (default: 0.5%)

#### Cost Parameters
- Slippage (e.g., 0.05%)
- Brokerage per order
- Exchange + statutory charges

#### Risk Parameters
- Capital
- Risk per trade (0.5%)
- Max trades/day (3)
- Max daily loss (1%)

---

### 8.4 State Model

The backtest engine maintains the following state:
- Current capital
- Open position (0 or 1 for MVP)
- Entry price
- Quantity
- Trades taken today
- Realized PnL (daily & cumulative)
- Algo enabled / disabled flag

State resets **at start of each trading day**.

---

### 8.5 Candle-by-Candle Execution Loop

For each trading day:
1. Reset daily state
2. For each 5-minute candle:
   - Update VWAP & indicators
   - Check time window constraints
   - Manage open position (SL / Target / Time exit)
   - Evaluate new entry if flat
   - Validate via risk manager
   - Execute order with slippage & costs
   - Update capital & logs
3. Force square-off at market close

---

### 8.6 Slippage & Costs

- Buy: price × (1 + slippage)
- Sell: price × (1 − slippage)
- Brokerage & taxes applied on entry and exit

---

### 8.7 Metrics Generated

- Net PnL
- Win rate
- Avg win / loss
- Expectancy
- Max drawdown
- Longest losing streak

---

## 9. Execution Flow Design

### 9.1 Order Lifecycle States

CREATED → RISK_APPROVED → ORDER_PLACED → PARTIALLY_FILLED → FILLED → EXIT_PLACED → EXIT_FILLED → CLOSED

---

### 9.2 Signal to Execution Flow

1. Strategy emits signal
2. Risk manager approves or rejects
3. Execution engine places order
4. Broker confirms fill
5. Position state updated
6. Exit monitored continuously

---

### 9.3 Entry Rules

- Market orders only
- One position at a time
- Fixed quantity
- Entry allowed only in time window

---

### 9.4 Exit Rules (Non-Negotiable)

Exit on:
- Stop-loss
- Target
- Time-based square-off
- Kill switch

Exit orders always take priority.

---

### 9.5 Kill Switches

Automatic:
- Max daily loss
- Broker outage
- Repeated order failure
- Market close

Manual:
- UI toggle

---

## 10. Repository & Folder Structure

```
algo-trading-mvp/
├── apps/ (backtest, paper, live)
├── core/
│   ├── strategy/
│   ├── indicators/
│   ├── risk/
│   ├── execution/
│   ├── broker/
│   └── models/
├── config/
├── data/
├── db/
├── ui/
├── tests/
└── README.md
```

### Core Rule
Apps orchestrate. **All trading logic lives in core/**.

---

## 11. Tech Stack

- Python: strategy, backtest
- Node.js / TypeScript: execution
- PostgreSQL / SQLite
- React (minimal UI)

---

## 12. Final Note

This MVP is designed to **prevent gambling behavior**, enforce discipline, and build **transferable fintech engineering skills**. Profitability is optional; safety and correctness are mandatory.

