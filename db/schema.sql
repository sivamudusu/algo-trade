-- Algo Trading MVP Database Schema
-- Risk-first design with comprehensive audit trails

-- ============================================================================
-- MARKET DATA TABLES
-- ============================================================================

-- Stores OHLCV data for backtesting and real-time analysis
CREATE TABLE market_data (
    id SERIAL PRIMARY KEY,
    symbol VARCHAR(20) NOT NULL,
    timestamp TIMESTAMP WITH TIME ZONE NOT NULL,
    timeframe VARCHAR(10) NOT NULL DEFAULT '5m', -- 5m, 1h, 1d etc
    open DECIMAL(12, 4) NOT NULL,
    high DECIMAL(12, 4) NOT NULL,
    low DECIMAL(12, 4) NOT NULL,
    close DECIMAL(12, 4) NOT NULL,
    volume BIGINT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,

    -- Ensure unique data points
    UNIQUE(symbol, timestamp, timeframe)
);

-- Index for fast time-series queries
CREATE INDEX idx_market_data_symbol_time ON market_data(symbol, timestamp DESC);
CREATE INDEX idx_market_data_timeframe ON market_data(timeframe, timestamp DESC);

-- Pre-computed indicators for strategy (VWAP, Volume SMA)
CREATE TABLE indicators (
    id SERIAL PRIMARY KEY,
    symbol VARCHAR(20) NOT NULL,
    timestamp TIMESTAMP WITH TIME ZONE NOT NULL,
    timeframe VARCHAR(10) NOT NULL DEFAULT '5m',
    vwap DECIMAL(12, 4), -- Volume Weighted Average Price
    volume_sma_20 BIGINT, -- 20-period Simple Moving Average of Volume
    price_deviation_pct DECIMAL(8, 4), -- (Price - VWAP) / VWAP * 100
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,

    UNIQUE(symbol, timestamp, timeframe)
);

CREATE INDEX idx_indicators_symbol_time ON indicators(symbol, timestamp DESC);

-- ============================================================================
-- TRADING TABLES
-- ============================================================================

-- Core position tracking - ONE position at a time for MVP
CREATE TABLE positions (
    id SERIAL PRIMARY KEY,
    symbol VARCHAR(20) NOT NULL,
    side VARCHAR(10) NOT NULL CHECK (side IN ('BUY', 'SELL')),
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    entry_price DECIMAL(12, 4) NOT NULL CHECK (entry_price > 0),
    current_price DECIMAL(12, 4),
    unrealized_pnl DECIMAL(12, 4) DEFAULT 0,
    realized_pnl DECIMAL(12, 4) DEFAULT 0,

    -- Strategy context
    strategy_name VARCHAR(50) NOT NULL DEFAULT 'VWAP_MEAN_REVERSION',
    entry_signal_reason TEXT, -- Why this position was taken

    -- Risk management
    stop_loss_price DECIMAL(12, 4) NOT NULL,
    target_price DECIMAL(12, 4),
    max_loss_amount DECIMAL(12, 4) NOT NULL, -- Max allowed loss in currency
    position_size_pct DECIMAL(6, 4) NOT NULL CHECK (position_size_pct <= 0.005), -- Max 0.5%

    -- Position lifecycle
    status VARCHAR(20) NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN', 'CLOSED')),
    opened_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    closed_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_positions_status ON positions(status, opened_at);
CREATE INDEX idx_positions_symbol ON positions(symbol, opened_at);

-- Order lifecycle management with comprehensive state tracking
CREATE TABLE orders (
    id SERIAL PRIMARY KEY,
    position_id INTEGER REFERENCES positions(id),

    -- Order identification
    broker_order_id VARCHAR(100), -- External broker order ID
    client_order_id VARCHAR(100) NOT NULL UNIQUE, -- Our internal tracking ID

    -- Order details
    symbol VARCHAR(20) NOT NULL,
    side VARCHAR(10) NOT NULL CHECK (side IN ('BUY', 'SELL')),
    order_type VARCHAR(20) NOT NULL DEFAULT 'MARKET' CHECK (order_type IN ('MARKET', 'LIMIT', 'STOP_LOSS')),
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    price DECIMAL(12, 4), -- NULL for market orders
    filled_quantity INTEGER DEFAULT 0,
    filled_price DECIMAL(12, 4), -- Average fill price

    -- Order lifecycle states
    status VARCHAR(30) NOT NULL DEFAULT 'CREATED' CHECK (status IN (
        'CREATED', 'RISK_APPROVED', 'SUBMITTED', 'PARTIALLY_FILLED',
        'FILLED', 'CANCELLED', 'REJECTED', 'FAILED'
    )),

    -- Risk validation
    risk_approved BOOLEAN DEFAULT FALSE,
    risk_approval_reason TEXT,
    risk_rejected_reason TEXT,

    -- Execution context
    strategy_signal VARCHAR(50), -- ENTRY_LONG, EXIT_TARGET, EXIT_STOP_LOSS, EXIT_TIME
    execution_reason TEXT, -- Human readable reason

    -- Costs and slippage
    brokerage_amount DECIMAL(10, 4) DEFAULT 0,
    tax_amount DECIMAL(10, 4) DEFAULT 0,
    slippage_amount DECIMAL(10, 4) DEFAULT 0,
    total_cost DECIMAL(12, 4) DEFAULT 0,

    -- Timestamps for performance analysis
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    submitted_at TIMESTAMP WITH TIME ZONE,
    filled_at TIMESTAMP WITH TIME ZONE,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_orders_status ON orders(status, created_at);
CREATE INDEX idx_orders_position ON orders(position_id);
CREATE INDEX idx_orders_client_id ON orders(client_order_id);

-- Completed trades with full PnL calculation
CREATE TABLE trades (
    id SERIAL PRIMARY KEY,
    position_id INTEGER NOT NULL REFERENCES positions(id),
    entry_order_id INTEGER NOT NULL REFERENCES orders(id),
    exit_order_id INTEGER NOT NULL REFERENCES orders(id),

    -- Trade summary
    symbol VARCHAR(20) NOT NULL,
    quantity INTEGER NOT NULL,
    entry_price DECIMAL(12, 4) NOT NULL,
    exit_price DECIMAL(12, 4) NOT NULL,

    -- PnL breakdown
    gross_pnl DECIMAL(12, 4) NOT NULL, -- Before costs
    total_costs DECIMAL(12, 4) NOT NULL, -- Brokerage + taxes + slippage
    net_pnl DECIMAL(12, 4) NOT NULL, -- After all costs
    pnl_percentage DECIMAL(8, 4) NOT NULL, -- Net PnL as % of capital risked

    -- Trade classification
    trade_result VARCHAR(10) NOT NULL CHECK (trade_result IN ('WIN', 'LOSS', 'BREAKEVEN')),
    exit_reason VARCHAR(30) NOT NULL CHECK (exit_reason IN (
        'TARGET_HIT', 'STOP_LOSS_HIT', 'TIME_BASED_EXIT', 'MANUAL_EXIT', 'SYSTEM_HALT'
    )),

    -- Strategy context
    strategy_name VARCHAR(50) NOT NULL DEFAULT 'VWAP_MEAN_REVERSION',
    entry_signal_details JSONB, -- Store signal parameters

    -- Timing analysis
    hold_duration_minutes INTEGER,
    entry_time TIMESTAMP WITH TIME ZONE NOT NULL,
    exit_time TIMESTAMP WITH TIME ZONE NOT NULL,
    trading_session_date DATE NOT NULL,

    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_trades_session_date ON trades(trading_session_date);
CREATE INDEX idx_trades_result ON trades(trade_result, trading_session_date);
CREATE INDEX idx_trades_symbol ON trades(symbol, trading_session_date);

-- ============================================================================
-- RISK MANAGEMENT TABLES
-- ============================================================================

-- Daily risk tracking and limits enforcement
CREATE TABLE daily_risk_summary (
    id SERIAL PRIMARY KEY,
    trading_date DATE NOT NULL UNIQUE,

    -- Position limits
    trades_taken INTEGER DEFAULT 0,
    max_trades_allowed INTEGER DEFAULT 3,

    -- PnL tracking
    realized_pnl DECIMAL(12, 4) DEFAULT 0,
    unrealized_pnl DECIMAL(12, 4) DEFAULT 0,
    total_pnl DECIMAL(12, 4) DEFAULT 0,

    -- Risk metrics
    capital_at_start DECIMAL(15, 2) NOT NULL,
    current_capital DECIMAL(15, 2) NOT NULL,
    daily_loss_limit DECIMAL(12, 4) NOT NULL, -- 1% of starting capital
    max_position_size DECIMAL(12, 4) NOT NULL, -- 0.5% of capital per trade

    -- Risk violations
    daily_limit_breached BOOLEAN DEFAULT FALSE,
    algo_disabled BOOLEAN DEFAULT FALSE,
    risk_violation_reason TEXT,

    -- System state
    trading_enabled BOOLEAN DEFAULT TRUE,
    last_updated TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Risk events log for audit trail
CREATE TABLE risk_events (
    id SERIAL PRIMARY KEY,
    event_type VARCHAR(50) NOT NULL CHECK (event_type IN (
        'DAILY_LIMIT_WARNING', 'DAILY_LIMIT_BREACH', 'POSITION_SIZE_VIOLATION',
        'MAX_TRADES_EXCEEDED', 'SYSTEM_HALT_TRIGGERED', 'MANUAL_OVERRIDE',
        'RISK_MANAGER_STARTED', 'RISK_MANAGER_STOPPED'
    )),
    severity VARCHAR(20) NOT NULL CHECK (severity IN ('INFO', 'WARNING', 'ERROR', 'CRITICAL')),
    message TEXT NOT NULL,
    context_data JSONB, -- Additional event data

    -- Related entities
    position_id INTEGER REFERENCES positions(id),
    order_id INTEGER REFERENCES orders(id),
    trading_date DATE,

    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_risk_events_type ON risk_events(event_type, created_at);
CREATE INDEX idx_risk_events_date ON risk_events(trading_date, severity);

-- ============================================================================
-- SYSTEM TABLES
-- ============================================================================

-- System configuration and parameters
CREATE TABLE system_config (
    id SERIAL PRIMARY KEY,
    config_key VARCHAR(100) NOT NULL UNIQUE,
    config_value TEXT NOT NULL,
    config_type VARCHAR(20) NOT NULL CHECK (config_type IN ('STRING', 'INTEGER', 'DECIMAL', 'BOOLEAN', 'JSON')),
    description TEXT,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Insert default configuration
INSERT INTO system_config (config_key, config_value, config_type, description) VALUES
('RISK_PER_TRADE_PCT', '0.005', 'DECIMAL', 'Maximum risk per trade as percentage of capital (0.5%)'),
('MAX_DAILY_LOSS_PCT', '0.01', 'DECIMAL', 'Maximum daily loss as percentage of capital (1%)'),
('MAX_TRADES_PER_DAY', '3', 'INTEGER', 'Maximum number of trades allowed per day'),
('TRADING_START_TIME', '09:30:00', 'STRING', 'Trading session start time (IST)'),
('TRADING_END_TIME', '15:30:00', 'STRING', 'Trading session end time (IST)'),
('SQUARE_OFF_TIME', '15:20:00', 'STRING', 'Forced square-off time (IST)'),
('SLIPPAGE_PCT', '0.0005', 'DECIMAL', 'Expected slippage percentage (0.05%)'),
('BROKERAGE_PER_ORDER', '20.0', 'DECIMAL', 'Brokerage cost per order (INR)'),
('STRATEGY_ENABLED', 'true', 'BOOLEAN', 'Whether strategy execution is enabled');

-- System health and monitoring
CREATE TABLE system_health (
    id SERIAL PRIMARY KEY,
    component VARCHAR(50) NOT NULL,
    status VARCHAR(20) NOT NULL CHECK (status IN ('HEALTHY', 'WARNING', 'CRITICAL', 'DOWN')),
    message TEXT,
    response_time_ms INTEGER,
    last_check TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,

    UNIQUE(component)
);

-- Insert system components to monitor
INSERT INTO system_health (component, status, message) VALUES
('market_data_service', 'DOWN', 'Not initialized'),
('risk_manager', 'DOWN', 'Not initialized'),
('strategy_engine', 'DOWN', 'Not initialized'),
('execution_engine', 'DOWN', 'Not initialized'),
('broker_api', 'DOWN', 'Not initialized');

-- ============================================================================
-- TRIGGERS AND FUNCTIONS
-- ============================================================================

-- Auto-update timestamps
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER update_positions_updated_at
    BEFORE UPDATE ON positions
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_orders_updated_at
    BEFORE UPDATE ON orders
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_system_config_updated_at
    BEFORE UPDATE ON system_config
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

-- ============================================================================
-- VIEWS FOR COMMON QUERIES
-- ============================================================================

-- Current open positions with unrealized PnL
CREATE VIEW v_open_positions AS
SELECT
    p.id,
    p.symbol,
    p.side,
    p.quantity,
    p.entry_price,
    p.current_price,
    p.unrealized_pnl,
    p.stop_loss_price,
    p.target_price,
    p.position_size_pct,
    p.opened_at,
    EXTRACT(EPOCH FROM (CURRENT_TIMESTAMP - p.opened_at)) / 60 AS hold_time_minutes
FROM positions p
WHERE p.status = 'OPEN';

-- Today's trading summary
CREATE VIEW v_daily_summary AS
SELECT
    CURRENT_DATE as trading_date,
    COUNT(t.id) as trades_completed,
    SUM(CASE WHEN t.trade_result = 'WIN' THEN 1 ELSE 0 END) as winning_trades,
    SUM(CASE WHEN t.trade_result = 'LOSS' THEN 1 ELSE 0 END) as losing_trades,
    SUM(t.net_pnl) as total_pnl,
    AVG(CASE WHEN t.trade_result = 'WIN' THEN t.net_pnl END) as avg_win,
    AVG(CASE WHEN t.trade_result = 'LOSS' THEN t.net_pnl END) as avg_loss,
    drs.capital_at_start,
    drs.current_capital,
    drs.daily_loss_limit,
    drs.trading_enabled
FROM trades t
RIGHT JOIN daily_risk_summary drs ON drs.trading_date = CURRENT_DATE
WHERE t.trading_session_date = CURRENT_DATE OR t.trading_session_date IS NULL
GROUP BY drs.capital_at_start, drs.current_capital, drs.daily_loss_limit, drs.trading_enabled;

-- ============================================================================
-- COMMENTS
-- ============================================================================

COMMENT ON TABLE market_data IS 'OHLCV market data for backtesting and real-time analysis';
COMMENT ON TABLE indicators IS 'Pre-computed technical indicators for strategy signals';
COMMENT ON TABLE positions IS 'Active and historical position tracking with risk controls';
COMMENT ON TABLE orders IS 'Complete order lifecycle management with audit trail';
COMMENT ON TABLE trades IS 'Completed trades with full PnL calculation and analysis';
COMMENT ON TABLE daily_risk_summary IS 'Daily risk limits and capital tracking';
COMMENT ON TABLE risk_events IS 'Audit log of all risk management events';
COMMENT ON TABLE system_config IS 'Configurable system parameters';
COMMENT ON TABLE system_health IS 'System component health monitoring';

-- ============================================================================
-- END OF SCHEMA
-- ============================================================================