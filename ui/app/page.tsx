"use client";

import { useState, useEffect } from "react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import {
  TrendingUp,
  TrendingDown,
  DollarSign,
  Activity,
  BarChart3,
  Target,
  AlertTriangle,
  Settings
} from "lucide-react";

import { PaperTradingPanel } from "@/components/trading/PaperTradingPanel";
import { BacktestingPanel } from "@/components/trading/BacktestingPanel";
import { PortfolioSummary } from "@/components/trading/PortfolioSummary";
import { MarketDataWidget } from "@/components/trading/MarketDataWidget";
import { SymbolSelector } from "@/components/trading/SymbolSelector";

export default function TradingDashboard() {
  const [activeTab, setActiveTab] = useState("paper-trading");
  const [selectedSymbol, setSelectedSymbol] = useState("NIFTY50"); // Default to NIFTY50
  const [apiStatus, setApiStatus] = useState({
    paperTrading: "unknown",
    backtesting: "unknown"
  });
  const [portfolioMetrics, setPortfolioMetrics] = useState({
    totalValue: 0,
    totalPnL: 0,
    activePositions: 0,
    totalTrades: 0
  });
  const [backtestStats, setBacktestStats] = useState({
    totalTests: 0,
    avgReturn: 0,
    bestReturn: 0
  });

  // Check API health on component mount
  useEffect(() => {
    checkApiHealth();
    fetchPortfolioMetrics();
    fetchBacktestStats();
    const interval = setInterval(() => {
      checkApiHealth();
      fetchPortfolioMetrics();
      fetchBacktestStats();
    }, 30000); // Check every 30 seconds
    return () => clearInterval(interval);
  }, []);

  const fetchPortfolioMetrics = async () => {
    try {
      // Get active sessions
      const sessionsResponse = await fetch("http://localhost:8000/api/sessions/");
      if (!sessionsResponse.ok) return;

      const sessions = await sessionsResponse.json();
      const activeSessions = sessions.filter((session: any) => session.is_running);

      let totalValue = 0;
      let totalPnL = 0;
      let totalPositions = 0;
      let totalTrades = 0;

      // Calculate metrics across all active sessions
      for (const session of activeSessions) {
        try {
          // Get portfolio summary for this session
          const portfolioResponse = await fetch(`http://localhost:8000/api/sessions/${session.session_id}/portfolio`);
          if (portfolioResponse.ok) {
            const portfolio = await portfolioResponse.json();
            totalValue += portfolio.total_value || 0;
            totalPnL += portfolio.total_pnl || 0;
            totalTrades += portfolio.total_trades || 0;
          }

          // Get positions for this session
          const positionsResponse = await fetch(`http://localhost:8000/api/sessions/${session.session_id}/positions`);
          if (positionsResponse.ok) {
            const positions = await positionsResponse.json();
            totalPositions += positions.length;
          }
        } catch (error) {
          console.error(`Error fetching data for session ${session.session_id}:`, error);
        }
      }

      setPortfolioMetrics({
        totalValue,
        totalPnL,
        activePositions: totalPositions,
        totalTrades
      });
    } catch (error) {
      console.error("Error fetching portfolio metrics:", error);
    }
  };

  const fetchBacktestStats = async () => {
    try {
      const response = await fetch("http://localhost:8001/api/backtests/");
      if (response.ok) {
        const backtests = await response.json();
        const completed = backtests.filter((bt: any) => bt.status === "completed");

        if (completed.length > 0) {
          const returns = completed.map((bt: any) => bt.total_return_pct || 0);
          setBacktestStats({
            totalTests: backtests.length,
            avgReturn: returns.reduce((a: number, b: number) => a + b, 0) / returns.length,
            bestReturn: Math.max(...returns)
          });
        } else {
          setBacktestStats({
            totalTests: backtests.length,
            avgReturn: 0,
            bestReturn: 0
          });
        }
      }
    } catch (error) {
      console.error("Error fetching backtest stats:", error);
    }
  };

  const checkApiHealth = async () => {
    try {
      // Check Paper Trading API
      const paperResponse = await fetch("http://localhost:8000/api/health");
      const paperStatus = paperResponse.ok ? "online" : "offline";

      // Check Backtesting API
      const backtestResponse = await fetch("http://localhost:8001/api/health");
      const backtestStatus = backtestResponse.ok ? "online" : "offline";

      setApiStatus({
        paperTrading: paperStatus,
        backtesting: backtestStatus
      });
    } catch (error) {
      setApiStatus({
        paperTrading: "offline",
        backtesting: "offline"
      });
    }
  };

  const getStatusColor = (status: string) => {
    switch (status) {
      case "online": return "bg-green-500";
      case "offline": return "bg-red-500";
      default: return "bg-gray-500";
    }
  };

  return (
    <div className="min-h-screen bg-gray-50 dark:bg-gray-900">
      {/* Header */}
      <header className="border-b bg-white dark:bg-gray-800 shadow-sm">
        <div className="mx-auto max-w-7xl px-4 py-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center space-x-4">
              <BarChart3 className="h-8 w-8 text-blue-600" />
              <div>
                <h1 className="text-2xl font-bold text-gray-900 dark:text-white">
                  Algo Trading Dashboard
                </h1>
                <p className="text-sm text-gray-600 dark:text-gray-300">
                  Paper Trading & Backtesting Platform
                </p>
              </div>
            </div>

            {/* API Status Indicators */}
            <div className="flex items-center space-x-4">
              <div className="flex items-center space-x-2">
                <div className={`h-2 w-2 rounded-full ${getStatusColor(apiStatus.paperTrading)}`} />
                <span className="text-sm text-gray-600 dark:text-gray-300">Paper API</span>
              </div>
              <div className="flex items-center space-x-2">
                <div className={`h-2 w-2 rounded-full ${getStatusColor(apiStatus.backtesting)}`} />
                <span className="text-sm text-gray-600 dark:text-gray-300">Backtest API</span>
              </div>
              <Button variant="outline" size="sm">
                <Settings className="h-4 w-4 mr-1" />
                Settings
              </Button>
            </div>
          </div>
        </div>
      </header>

      {/* Main Content */}
      <main className="mx-auto max-w-7xl px-4 py-6">
        {/* API Status Alert */}
        {(apiStatus.paperTrading === "offline" || apiStatus.backtesting === "offline") && (
          <Alert className="mb-6">
            <AlertTriangle className="h-4 w-4" />
            <AlertTitle>API Connection Issues</AlertTitle>
            <AlertDescription>
              {apiStatus.paperTrading === "offline" && "Paper Trading API is offline. "}
              {apiStatus.backtesting === "offline" && "Backtesting API is offline. "}
              Please ensure the backend servers are running.
              <div className="mt-2 space-x-2">
                <code className="text-sm bg-gray-100 dark:bg-gray-800 px-1 py-0.5 rounded">
                  python start_paper_api.py
                </code>
                <code className="text-sm bg-gray-100 dark:bg-gray-800 px-1 py-0.5 rounded">
                  python start_backtest_api.py
                </code>
              </div>
            </AlertDescription>
          </Alert>
        )}

        {/* Quick Stats */}
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4 mb-8">
          <Card>
            <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
              <CardTitle className="text-sm font-medium">Total Portfolio Value</CardTitle>
              <DollarSign className="h-4 w-4 text-muted-foreground" />
            </CardHeader>
            <CardContent>
              <div className="text-2xl font-bold">${portfolioMetrics.totalValue.toFixed(2)}</div>
              <p className="text-xs text-muted-foreground">
                <span className={portfolioMetrics.totalPnL >= 0 ? "text-green-600" : "text-red-600"}>
                  {portfolioMetrics.totalPnL >= 0 ? '+' : ''}${portfolioMetrics.totalPnL.toFixed(2)} today
                </span>
              </p>
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
              <CardTitle className="text-sm font-medium">Active Positions</CardTitle>
              <Target className="h-4 w-4 text-muted-foreground" />
            </CardHeader>
            <CardContent>
              <div className="text-2xl font-bold">{portfolioMetrics.activePositions}</div>
              <p className="text-xs text-muted-foreground">
                Across all sessions
              </p>
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
              <CardTitle className="text-sm font-medium">Today's P&L</CardTitle>
              {portfolioMetrics.totalPnL >= 0 ? (
                <TrendingUp className="h-4 w-4 text-green-600" />
              ) : (
                <TrendingDown className="h-4 w-4 text-red-600" />
              )}
            </CardHeader>
            <CardContent>
              <div className={`text-2xl font-bold ${portfolioMetrics.totalPnL >= 0 ? 'text-green-600' : 'text-red-600'}`}>
                ${portfolioMetrics.totalPnL.toFixed(2)}
              </div>
              <p className="text-xs text-muted-foreground">
                <span className={portfolioMetrics.totalPnL >= 0 ? "text-green-600" : "text-red-600"}>
                  {portfolioMetrics.totalTrades} total trades
                </span>
              </p>
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
              <CardTitle className="text-sm font-medium">Avg. Backtest Return</CardTitle>
              <BarChart3 className="h-4 w-4 text-muted-foreground" />
            </CardHeader>
            <CardContent>
              <div className={`text-2xl font-bold ${backtestStats.avgReturn >= 0 ? 'text-green-600' : 'text-red-600'}`}>
                {backtestStats.avgReturn >= 0 ? '+' : ''}{backtestStats.avgReturn.toFixed(2)}%
              </div>
              <p className="text-xs text-muted-foreground">
                From {backtestStats.totalTests} simulations
              </p>
            </CardContent>
          </Card>
        </div>

        {/* Main Tabs */}
        <Tabs value={activeTab} onValueChange={setActiveTab}>
          <TabsList className="grid w-full grid-cols-3">
            <TabsTrigger value="paper-trading">Paper Trading</TabsTrigger>
            <TabsTrigger value="backtesting">Backtesting</TabsTrigger>
            <TabsTrigger value="portfolio">Portfolio</TabsTrigger>
          </TabsList>

          <TabsContent value="paper-trading" className="mt-6">
            <div className="grid gap-6 lg:grid-cols-3">
              <div className="lg:col-span-2">
                <PaperTradingPanel
                  apiStatus={apiStatus.paperTrading}
                  selectedSymbol={selectedSymbol}
                />
              </div>
              <div className="space-y-6">
                <SymbolSelector
                  selectedSymbol={selectedSymbol}
                  onSymbolChange={setSelectedSymbol}
                />
                <MarketDataWidget symbol={selectedSymbol} />
                <PortfolioSummary />
              </div>
            </div>
          </TabsContent>

          <TabsContent value="backtesting" className="mt-6">
            <div className="grid gap-6 lg:grid-cols-4">
              <div className="lg:col-span-3">
                <BacktestingPanel
                  apiStatus={apiStatus.backtesting}
                  selectedSymbol={selectedSymbol}
                />
              </div>
              <div>
                <SymbolSelector
                  selectedSymbol={selectedSymbol}
                  onSymbolChange={setSelectedSymbol}
                />
              </div>
            </div>
          </TabsContent>

          <TabsContent value="portfolio" className="mt-6">
            <div className="grid gap-6 lg:grid-cols-3">
              <div className="lg:col-span-2">
                <PortfolioSummary />
              </div>
              <div className="space-y-6">
                <SymbolSelector
                  selectedSymbol={selectedSymbol}
                  onSymbolChange={setSelectedSymbol}
                />
                <MarketDataWidget symbol={selectedSymbol} />
              </div>
            </div>
          </TabsContent>
        </Tabs>
      </main>
    </div>
  );
}