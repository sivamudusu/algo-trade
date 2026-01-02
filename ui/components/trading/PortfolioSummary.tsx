"use client";

import { useState, useEffect } from "react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  TrendingUp,
  TrendingDown,
  DollarSign,
  Target,
  Activity,
  RefreshCw
} from "lucide-react";

interface Position {
  id: number;
  symbol: string;
  side: string;
  quantity: number;
  entry_price: number;
  current_price?: number;
  unrealized_pnl?: number;
  stop_loss_price?: number;
  target_price?: number;
  strategy_name: string;
  opened_at: string;
}

export function PortfolioSummary() {
  const [positions, setPositions] = useState<Position[]>([]);
  const [portfolioValue, setPortfolioValue] = useState(0);
  const [totalPnL, setTotalPnL] = useState(0);
  const [loading, setLoading] = useState(false);

  const fetchPortfolioData = async () => {
    setLoading(true);
    try {
      // Get the active session from the sessions list
      const sessionsResponse = await fetch(`http://localhost:8000/api/sessions/`);
      if (!sessionsResponse.ok) {
        console.error("Failed to fetch sessions");
        return;
      }

      const sessions = await sessionsResponse.json();
      const activeSession = sessions.find((session: any) => session.is_running);

      if (!activeSession) {
        // No active session, reset data
        setPositions([]);
        setPortfolioValue(0);
        setTotalPnL(0);
        return;
      }

      const response = await fetch(`http://localhost:8000/api/sessions/${activeSession.session_id}/positions`);
      if (response.ok) {
        const data = await response.json();
        setPositions(data);

        // Calculate totals
        const totalValue = data.reduce((sum: number, pos: Position) =>
          sum + (pos.current_price || pos.entry_price) * pos.quantity, 0
        );
        const totalUnrealizedPnL = data.reduce((sum: number, pos: Position) =>
          sum + (pos.unrealized_pnl || 0), 0
        );

        setPortfolioValue(totalValue);
        setTotalPnL(totalUnrealizedPnL);
      }
    } catch (error) {
      console.error("Failed to fetch portfolio data:", error);
    }
    setLoading(false);
  };

  useEffect(() => {
    fetchPortfolioData();
    const interval = setInterval(fetchPortfolioData, 30000); // Refresh every 30 seconds
    return () => clearInterval(interval);
  }, []);

  const formatCurrency = (value: number) => {
    return new Intl.NumberFormat('en-US', {
      style: 'currency',
      currency: 'USD'
    }).format(value);
  };

  const formatPercent = (value: number) => {
    return `${value >= 0 ? '+' : ''}${value.toFixed(2)}%`;
  };

  const getPnLColor = (value: number) => {
    return value >= 0 ? 'text-green-600' : 'text-red-600';
  };

  return (
    <Card>
      <CardHeader className="flex flex-row items-center justify-between">
        <CardTitle>Portfolio Summary</CardTitle>
        <Button
          variant="outline"
          size="sm"
          onClick={fetchPortfolioData}
          disabled={loading}
        >
          <RefreshCw className={`h-4 w-4 mr-1 ${loading ? 'animate-spin' : ''}`} />
          Refresh
        </Button>
      </CardHeader>
      <CardContent className="space-y-6">
        {/* Portfolio Value */}
        <div className="grid grid-cols-2 gap-4">
          <div className="space-y-2">
            <div className="flex items-center space-x-2">
              <DollarSign className="h-4 w-4 text-gray-500" />
              <span className="text-sm font-medium">Portfolio Value</span>
            </div>
            <div className="text-2xl font-bold">{formatCurrency(portfolioValue)}</div>
          </div>
          <div className="space-y-2">
            <div className="flex items-center space-x-2">
              {totalPnL >= 0 ? (
                <TrendingUp className="h-4 w-4 text-green-600" />
              ) : (
                <TrendingDown className="h-4 w-4 text-red-600" />
              )}
              <span className="text-sm font-medium">Unrealized P&L</span>
            </div>
            <div className={`text-2xl font-bold ${getPnLColor(totalPnL)}`}>
              {formatCurrency(totalPnL)}
            </div>
          </div>
        </div>

        {/* Quick Stats */}
        <div className="grid grid-cols-3 gap-4 pt-4 border-t">
          <div className="text-center">
            <div className="text-sm text-gray-500">Open Positions</div>
            <div className="text-xl font-semibold">{positions.length}</div>
          </div>
          <div className="text-center">
            <div className="text-sm text-gray-500">Long Positions</div>
            <div className="text-xl font-semibold">
              {positions.filter(p => p.side === 'BUY').length}
            </div>
          </div>
          <div className="text-center">
            <div className="text-sm text-gray-500">Short Positions</div>
            <div className="text-xl font-semibold">
              {positions.filter(p => p.side === 'SELL').length}
            </div>
          </div>
        </div>

        {/* Positions List */}
        <div className="space-y-3">
          <h3 className="text-sm font-medium flex items-center">
            <Target className="h-4 w-4 mr-1" />
            Open Positions
          </h3>

          {positions.length === 0 ? (
            <div className="text-center py-4 text-gray-500 text-sm">
              No open positions
            </div>
          ) : (
            <div className="space-y-2 max-h-48 overflow-y-auto">
              {positions.map((position) => (
                <div
                  key={position.id}
                  className="flex items-center justify-between p-3 bg-gray-50 dark:bg-gray-800 rounded-lg"
                >
                  <div className="flex-1">
                    <div className="flex items-center space-x-2">
                      <span className="font-medium">{position.symbol}</span>
                      <Badge variant={position.side === 'BUY' ? 'default' : 'secondary'}>
                        {position.side}
                      </Badge>
                    </div>
                    <div className="text-sm text-gray-600 dark:text-gray-400">
                      {position.quantity} @ {formatCurrency(position.entry_price)}
                    </div>
                  </div>
                  <div className="text-right">
                    <div className={`font-medium ${getPnLColor(position.unrealized_pnl || 0)}`}>
                      {formatCurrency(position.unrealized_pnl || 0)}
                    </div>
                    <div className="text-sm text-gray-500">
                      {position.current_price ? formatCurrency(position.current_price) : 'N/A'}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Live Updates Indicator */}
        <div className="flex items-center justify-center pt-4 border-t">
          <div className="flex items-center space-x-2 text-sm text-gray-500">
            <Activity className="h-3 w-3" />
            <span>Live updates every 30 seconds</span>
          </div>
        </div>
      </CardContent>
    </Card>
  );
}