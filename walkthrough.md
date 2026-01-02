Application Architecture and Workflow
1. Overview
The Algo Trading System is designed to simulate a real institutional trading environment. It consists of three main layers:

Data Layer: Fetches real-time and historical market data (Upstox/Yahoo).
Core Engine: Processes data, runs strategies, and executes orders (
PaperTradingEngine
).
User Interface: Next.js Dashboard for monitoring and control.
2. Step-by-Step Workflow
Phase 1: Session Initialization
When you click "New Session" and "Start":

Bootstrap: The 
PaperTradingSession
 initializes.
Backfill: The system fetches the last 5 days of 1-minute data from the provider (Upstox/Yahoo) to warm up the chart and indicators.
Connection: It connects to the 
PaperBroker
, which simulates a real brokerage account with ₹1,00,000 capital.
Phase 2: The Real-Time Loop
Once active, the 
PaperTradingEngine
 enters a continuous loop (running every few seconds):

Market Data Event:

The system fetches the latest "Quote" (Price, Volume) from Upstox.
This data is saved to the database. High/Low/Close values are updated for the current minute candle.
The UI updates the Live Chart via a WebSocket connection.
Strategy Analysis (
SignalGenerator
):

The latest price is passed to the Strategy logic (e.g., VWAP Mean Reversion).
The strategy calculates indicators (VWAP, RSI, etc.) using the history + new data.
Decision: It decides to BUY, SELL, or HOLD.
current configuration is conservative and defaults to HOLD for safety during testing.
Execution (ExecutionEngine):

If a BUY/SELL signal is generated, it is sent to the Execution Engine.
The engine validates the order (Risk Checks: Max Drawdown, Stop Loss).
If valid, it sends the order to the 
PaperBroker
.
Portfolio Update (
RealTimePortfolioTracker
):

The broker "fills" the order at the current market price (simulating slippage/commission).
Your Positions and Cash Balance are updated.
Unrealized PnL is recalculated immediately based on the new current price.
Formula: 
(Current Price - Entry Price) * Quantity
.
3. Why did you see 50 PnL?
If the system placed a trade (even a test one), and the price moved by ₹0.50 on 100 shares, you would see ₹50.
Since we just reset the database, any "ghost" trades are gone. The system will now only trade if the Strategy explicitly triggers it.
4. Automation
Yes, the system is fully automatic. Once started, it runs the "Real-Time Loop" autonomously.
You can Pause or Stop it at any time from the dashboard.
You can also Force Exit all positions if needed.
Next Steps:

Watch the "Live Chart" to see the candles forming.
Monitor "Signals" in the dashboard to see when the strategy decides to trade.
