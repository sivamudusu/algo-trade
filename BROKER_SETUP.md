# Broker Configuration Guide

## Current Broker Status

The algo trading system currently supports **simulated trading only** through the PaperBroker implementation. This is designed for safety and testing purposes.

### Available Broker Types

1. **PaperBroker** (✅ **Currently Implemented**)
   - **Type**: Simulation/Mock broker
   - **Purpose**: Testing strategies without real money
   - **Features**:
     - Realistic order execution simulation
     - Configurable slippage and commission
     - Portfolio tracking
     - No real API connections required
   - **Configuration**:
     ```json
     {
       "broker_type": "paper",
       "initial_capital": 100000,
       "commission_per_order": 20,
       "slippage_buy_pct": 0.0005,
       "slippage_sell_pct": 0.0005
     }
     ```

2. **Future Real Brokers** (🚧 **Planned**)
   - **Zerodha**: India's largest retail broker
   - **Upstox**: Indian discount broker
   - **Interactive Brokers**: Global broker
   - **Alpaca**: US commission-free trading

## How the System Works

### Paper Trading Mode (Current)
```
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│   Strategy      │    │   PaperBroker   │    │   Simulated     │
│   Engine        │───▶│   (Mock)        │───▶│   Portfolio     │
│                 │    │                 │    │   (In Memory)   │
└─────────────────┘    └─────────────────┘    └─────────────────┘
```

### Future Live Trading Mode
```
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│   Strategy      │    │   Live Broker   │    │   Real          │
│   Engine        │───▶│   (Zerodha/etc) │───▶│   Brokerage     │
│                 │    │                 │    │   Account       │
└─────────────────┘    └─────────────────┘    └─────────────────┘
```

## Risk Management for Different Modes

### Paper Trading (Current)
- **Capital**: Simulated money only
- **Risk**: No financial risk
- **Purpose**: Strategy testing and validation
- **Configuration**:
  - Risk per trade: 0.5%
  - Max daily loss: 2%
  - Max trades per day: 3

### Live Trading (Future)
- **Capital**: Real money
- **Risk**: Actual financial risk
- **Purpose**: Real trading with verified strategies
- **Enhanced Risk Controls**:
  - Kill switches
  - Position size limits
  - Real-time risk monitoring
  - Broker-level stop losses

## Configuration Examples

### Paper Trading Session (Current)
```python
# Through API
session_config = {
    "symbol": "RELIANCE.NS",
    "initial_capital": 100000,
    "strategy_type": "VWAPMeanReversionStrategy",
    "broker_config": {
        "commission_per_order": 20,
        "slippage_buy_pct": 0.0005,
        "slippage_sell_pct": 0.0005
    }
}
```

### Future Zerodha Integration (Planned)
```python
zerodha_config = {
    "broker_type": "zerodha",
    "api_key": "your_api_key",
    "api_secret": "your_secret",
    "access_token": "session_token",
    "sandbox_mode": True,  # For testing
    "risk_limits": {
        "max_order_value": 50000,
        "max_positions": 5,
        "daily_loss_limit": 1000
    }
}
```

## How to Switch to Live Trading (When Available)

1. **Choose Your Broker**
   - Research supported brokers
   - Open brokerage account
   - Get API credentials

2. **Update Configuration**
   ```python
   from core.brokers import BrokerFactory, BrokerType

   # Instead of paper broker
   broker = BrokerFactory.create_live_broker(
       broker_type=BrokerType.ZERODHA,
       config=zerodha_config
   )
   ```

3. **Enhanced Risk Management**
   - Lower position sizes
   - Stricter stop losses
   - Real-time monitoring
   - Gradual capital deployment

## Market Data Sources

### Current (Paper Trading)
- **Source**: Yahoo Finance (delayed/historical)
- **Purpose**: Strategy testing and backtesting
- **Latency**: Not critical for simulation
- **Cost**: Free

### Future (Live Trading)
- **Real-time Data**: Required for live trading
- **Sources**:
  - Zerodha Kite Connect
  - NSE/BSE direct feeds
  - Bloomberg/Reuters APIs
- **Latency**: Sub-second required
- **Cost**: Subscription based

## Safety Features

### Current Paper Trading Safety
- ✅ No real money at risk
- ✅ Strategy validation
- ✅ Risk parameter testing
- ✅ Portfolio simulation

### Future Live Trading Safety (Planned)
- 🚧 API-level position limits
- 🚧 Broker account restrictions
- 🚧 Real-time risk monitoring
- 🚧 Emergency kill switches
- 🚧 Daily/weekly loss limits
- 🚧 Position size validation

## Testing Strategy Before Live Trading

### Phase 1: Paper Trading (Current)
1. Test strategy with simulated data
2. Validate risk parameters
3. Monitor performance metrics
4. Refine strategy logic

### Phase 2: Sandbox Testing (Future)
1. Use broker sandbox environment
2. Test API integrations
3. Validate order routing
4. Test risk controls

### Phase 3: Live Trading with Small Capital
1. Start with minimal capital
2. Monitor real execution
3. Compare with paper results
4. Gradually increase position sizes

## Current API Endpoints

The paper trading APIs provide all the same interfaces that will be used for live trading:

- **Sessions**: `/api/sessions/` - Create and manage trading sessions
- **Portfolio**: `/api/sessions/{id}/portfolio` - Real-time portfolio tracking
- **Positions**: `/api/sessions/{id}/positions` - Position management
- **Orders**: Order placement and tracking (simulated)

When live trading is implemented, the same APIs will work with real brokers.

## Development Roadmap

### ✅ **Phase 1: Foundation** (Complete)
- Paper trading implementation
- Risk management framework
- Strategy engine
- API infrastructure

### 🚧 **Phase 2: Live Trading** (Future)
- Broker API integrations
- Real-time data feeds
- Enhanced risk controls
- Production monitoring

### 📋 **Phase 3: Advanced Features** (Future)
- Multi-broker support
- Options trading
- Portfolio optimization
- Advanced analytics

## Important Notes

⚠️ **Current State**: The system operates entirely in simulation mode using the PaperBroker. No real trades are executed, and no real money is at risk.

🎯 **Purpose**: This allows safe strategy development, testing, and validation before moving to live trading.

🔧 **Extensibility**: The broker factory pattern is designed to easily add real broker implementations when ready.

For questions about broker integration or live trading features, please refer to the development roadmap or contact the development team.