"use client";

import { useState, useEffect } from "react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Alert, AlertDescription } from "@/components/ui/alert";
import {
  PlayCircle,
  BarChart3,
  Calendar,
  TrendingUp,
  DollarSign,
  Target,
  RefreshCw,
  Plus,
  ArrowRight,
  ChevronRight
} from "lucide-react";

interface BacktestingPanelProps {
  apiStatus: string;
  selectedSymbol?: string;
}

interface BacktestResult {
  backtest_id: string;
  name: string;
  symbol: string;
  start_date: string;
  end_date: string;
  initial_capital: number;
  status: string;
  strategy_type: string;
  total_return_pct?: number;
  final_capital?: number;
  error?: string;
  created_at: string;
}

export function BacktestingPanel({ apiStatus, selectedSymbol = "NIFTY50" }: BacktestingPanelProps) {
  const [backtests, setBacktests] = useState<BacktestResult[]>([]);
  const [loading, setLoading] = useState(false);
  const [showCreateForm, setShowCreateForm] = useState(false);
  const [selectedBacktestId, setSelectedBacktestId] = useState<string | null>(null);
  const [detailedResult, setDetailedResult] = useState<any>(null);
  const [strategies, setStrategies] = useState<any[]>([]);
  const [selectedStrategy, setSelectedStrategy] = useState<any>(null);
  const [strategyParameters, setStrategyParameters] = useState<any>({});
  const [newBacktest, setNewBacktest] = useState({
    name: "",
    symbol: selectedSymbol,
    start_date: "2025-01-01",
    end_date: "2025-12-31",
    initial_capital: 100000,
    strategy_type: "ProfitOptimizedVWAPStrategy"
  });

  useEffect(() => {
    if (apiStatus === "online") {
      fetchBacktests();
      fetchStrategies();
    }
  }, [apiStatus]);

  // Update symbol when selectedSymbol changes
  useEffect(() => {
    setNewBacktest(prev => ({
      ...prev,
      symbol: selectedSymbol
    }));
  }, [selectedSymbol]);

  const fetchBacktests = async () => {
    try {
      const response = await fetch("http://localhost:8001/api/backtests/");
      if (response.ok) {
        const data = await response.json();
        setBacktests(data);
      }
    } catch (error) {
      console.error("Failed to fetch backtests:", error);
    }
  };

  const fetchStrategies = async () => {
    try {
      const response = await fetch("http://localhost:8001/api/strategies/");
      if (response.ok) {
        const data = await response.json();
        setStrategies(data);

        // Set default strategy if available
        if (data.length > 0) {
          const defaultStrategy = data.find((s: any) => s.name === "ProfitOptimizedVWAPStrategy") || data[0];
          setSelectedStrategy(defaultStrategy);
          setNewBacktest(prev => ({ ...prev, strategy_type: defaultStrategy.name }));
          initializeStrategyParameters(defaultStrategy);
        }
      }
    } catch (error) {
      console.error("Failed to fetch strategies:", error);
    }
  };

  const handleStrategyChange = (strategyName: string) => {
    const strategy = strategies.find(s => s.name === strategyName);
    if (strategy) {
      setSelectedStrategy(strategy);
      setNewBacktest(prev => ({ ...prev, strategy_type: strategyName }));
      initializeStrategyParameters(strategy);
    }
  };

  const initializeStrategyParameters = (strategy: any) => {
    if (!strategy?.parameters) return;

    const defaultParams: any = {};
    Object.entries(strategy.parameters).forEach(([key, param]: [string, any]) => {
      defaultParams[key] = param.default;
    });
    setStrategyParameters(defaultParams);
  };

  const updateStrategyParameter = (paramName: string, value: any) => {
    setStrategyParameters(prev => ({
      ...prev,
      [paramName]: value
    }));
  };

  const fetchBacktestResults = async (backtestId: string) => {
    setSelectedBacktestId(backtestId);
    setLoading(true);
    try {
      const response = await fetch(`http://localhost:8001/api/backtests/${backtestId}/results`);
      if (response.ok) {
        const data = await response.json();
        setDetailedResult(data);
      }
    } catch (error) {
      console.error("Failed to fetch backtest results:", error);
    }
    setLoading(false);
  };

  const createBacktest = async () => {
    setLoading(true);
    try {
      const backtestConfig = {
        ...newBacktest,
        strategy_config: {
          strategy_type: newBacktest.strategy_type,
          parameters: strategyParameters
        }
      };

      const response = await fetch("http://localhost:8001/api/backtests/", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(backtestConfig)
      });

      if (response.ok) {
        const backtest = await response.json();
        setBacktests([...backtests, backtest]);
        setShowCreateForm(false);
        setNewBacktest({
          name: "",
          symbol: selectedSymbol,
          start_date: "2025-01-01",
          end_date: "2025-12-31",
          initial_capital: 100000,
          strategy_type: "ProfitOptimizedVWAPStrategy"
        });
        setStrategyParameters({});
        fetchBacktests(); // Refresh list to get proper state
      }
    } catch (error) {
      console.error("Failed to create backtest:", error);
    }
    setLoading(false);
  };

  if (apiStatus !== "online") {
    return (
      <Card>
        <CardHeader>
          <CardTitle>Backtesting Dashboard</CardTitle>
        </CardHeader>
        <CardContent>
          <Alert variant="destructive">
            <AlertDescription>
              Backtesting API is offline. Please start the backend service to access results.
            </AlertDescription>
          </Alert>
        </CardContent>
      </Card>
    );
  }

  // Calculate aggregate metrics
  const completedTests = backtests.filter(b => b.status === "completed");
  const runningTestsCount = backtests.filter(b => b.status === "running").length;
  const avgReturn = completedTests.length > 0
    ? completedTests.reduce((acc, curr) => acc + (curr.total_return_pct || 0), 0) / completedTests.length
    : 0;

  return (
    <div className="space-y-6">
      {/* Top Metrics Row */}
      <div className="grid gap-6 lg:grid-cols-4">
        <Card className="bg-white dark:bg-gray-800 shadow-sm transition-all hover:shadow-md border-none">
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-semibold uppercase tracking-wider text-gray-500">Total Backtests</CardTitle>
            <BarChart3 className="h-5 w-5 text-blue-500" />
          </CardHeader>
          <CardContent>
            <div className="text-3xl font-bold">{backtests.length}</div>
            <p className="text-xs text-gray-400 mt-1">Stored strategy evaluations</p>
          </CardContent>
        </Card>

        <Card className="bg-white dark:bg-gray-800 shadow-sm transition-all hover:shadow-md border-none">
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-semibold uppercase tracking-wider text-gray-500">Running Tests</CardTitle>
            <PlayCircle className="h-5 w-5 text-green-500 animate-pulse" />
          </CardHeader>
          <CardContent>
            <div className="text-3xl font-bold">{runningTestsCount}</div>
            <p className="text-xs text-gray-400 mt-1">Currently executing</p>
          </CardContent>
        </Card>

        <Card className="bg-white dark:bg-gray-800 shadow-sm transition-all hover:shadow-md border-none">
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-semibold uppercase tracking-wider text-gray-500">Avg. Return</CardTitle>
            <TrendingUp className={`h-5 w-5 ${avgReturn >= 0 ? "text-green-500" : "text-red-500"}`} />
          </CardHeader>
          <CardContent>
            <div className={`text-3xl font-bold ${avgReturn >= 0 ? "text-green-600" : "text-red-600"}`}>
              {avgReturn >= 0 ? "+" : ""}{avgReturn.toFixed(2)}%
            </div>
            <p className="text-xs text-gray-400 mt-1">Across all completed runs</p>
          </CardContent>
        </Card>

        <Card className="bg-blue-600 dark:bg-blue-700 shadow-sm transition-all hover:shadow-md border-none text-white overflow-hidden relative">
          <div className="absolute top-0 right-0 p-3 opacity-10">
            <Plus className="h-24 w-24 -mr-8 -mt-8" />
          </div>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm font-semibold uppercase tracking-wider text-blue-100">New Strategy Test</CardTitle>
          </CardHeader>
          <CardContent>
            <Button
              variant="secondary"
              className="w-full mt-2 font-bold shadow-sm"
              onClick={() => setShowCreateForm(true)}
            >
              Analyze Strategy
            </Button>
          </CardContent>
        </Card>
      </div>

      {/* Main Results Area */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Results List */}
        <Card className={`lg:col-span-${detailedResult ? '1' : '3'} border-none shadow-sm h-fit`}>
          <CardHeader className="flex flex-row items-center justify-between">
            <div>
              <CardTitle>History & Status</CardTitle>
              <p className="text-sm text-gray-500">View recent backtesting executions</p>
            </div>
            <Button variant="ghost" size="sm" onClick={fetchBacktests}>
              <RefreshCw className="h-4 w-4" />
            </Button>
          </CardHeader>
          <CardContent>
            {showCreateForm && (
              <div className="mb-6 p-5 border-2 border-dashed border-blue-200 dark:border-blue-900 rounded-xl bg-blue-50/30 dark:bg-blue-900/10">
                <h3 className="text-lg font-bold mb-4 text-blue-900 dark:text-blue-100">Configure Strategy Test</h3>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  <div className="space-y-1">
                    <label className="text-xs font-bold uppercase text-gray-500">Test Name</label>
                    <Input
                      value={newBacktest.name}
                      onChange={(e) => setNewBacktest({ ...newBacktest, name: e.target.value })}
                      placeholder="e.g. RELIANCE VWAP Dec 2025"
                      className="bg-white"
                    />
                  </div>
                  <div className="space-y-1">
                    <label className="text-xs font-bold uppercase text-gray-500">Symbol</label>
                    <Input
                      value={newBacktest.symbol}
                      onChange={(e) => setNewBacktest({ ...newBacktest, symbol: e.target.value })}
                      className="bg-white"
                    />
                  </div>
                  <div className="space-y-1">
                    <label className="text-xs font-bold uppercase text-gray-500">Start Date</label>
                    <Input
                      type="date"
                      value={newBacktest.start_date}
                      onChange={(e) => setNewBacktest({ ...newBacktest, start_date: e.target.value })}
                      className="bg-white"
                    />
                  </div>
                  <div className="space-y-1">
                    <label className="text-xs font-bold uppercase text-gray-500">End Date</label>
                    <Input
                      type="date"
                      value={newBacktest.end_date}
                      onChange={(e) => setNewBacktest({ ...newBacktest, end_date: e.target.value })}
                      className="bg-white"
                    />
                  </div>
                  <div className="space-y-1">
                    <label className="text-xs font-bold uppercase text-gray-500">Capital</label>
                    <Input
                      type="number"
                      value={newBacktest.initial_capital}
                      onChange={(e) => setNewBacktest({ ...newBacktest, initial_capital: Number(e.target.value) })}
                      className="bg-white"
                    />
                  </div>
                  <div className="space-y-1">
                    <label className="text-xs font-bold uppercase text-gray-500">Strategy</label>
                    <select
                      className="w-full h-10 p-2 border rounded-md bg-white text-sm"
                      value={newBacktest.strategy_type}
                      onChange={(e) => handleStrategyChange(e.target.value)}
                    >
                      {strategies.map((strategy) => (
                        <option key={strategy.name} value={strategy.name}>
                          {strategy.description || strategy.name}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>

                {/* Strategy Parameters */}
                {selectedStrategy && Object.keys(selectedStrategy.parameters || {}).length > 0 && (
                  <div className="mt-6 pt-4 border-t border-blue-200">
                    <h4 className="text-sm font-bold mb-3 text-blue-900">Strategy Parameters</h4>
                    <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
                      {Object.entries(selectedStrategy.parameters).map(([paramName, paramConfig]: [string, any]) => (
                        <div key={paramName} className="space-y-1">
                          <label className="text-xs font-bold uppercase text-gray-500">
                            {paramName.replace(/_/g, ' ').replace(/\b\w/g, l => l.toUpperCase())}
                          </label>
                          {paramConfig.type === 'int' ? (
                            <Input
                              type="number"
                              step="1"
                              min={paramConfig.min}
                              max={paramConfig.max}
                              value={strategyParameters[paramName] || paramConfig.default}
                              onChange={(e) => updateStrategyParameter(paramName, parseInt(e.target.value))}
                              className="bg-white text-sm"
                              placeholder={paramConfig.default?.toString()}
                            />
                          ) : (
                            <Input
                              type="number"
                              step="0.01"
                              min={paramConfig.min}
                              max={paramConfig.max}
                              value={strategyParameters[paramName] || paramConfig.default}
                              onChange={(e) => updateStrategyParameter(paramName, parseFloat(e.target.value))}
                              className="bg-white text-sm"
                              placeholder={paramConfig.default?.toString()}
                            />
                          )}
                          <p className="text-xs text-gray-400">
                            Default: {paramConfig.default} {paramConfig.min !== undefined && paramConfig.max !== undefined &&
                            `(${paramConfig.min}-${paramConfig.max})`}
                          </p>
                        </div>
                      ))}
                    </div>

                    {/* Strategy Info */}
                    {selectedStrategy.name === "ProfitOptimizedVWAPStrategy" && (
                      <div className="mt-4 p-3 bg-gradient-to-r from-green-50 to-blue-50 border border-green-200 rounded-lg">
                        <div className="flex items-center space-x-2 mb-1">
                          <TrendingUp className="h-4 w-4 text-green-600" />
                          <span className="text-xs font-bold text-green-800 uppercase tracking-wide">Data-Optimized Strategy</span>
                        </div>
                        <p className="text-xs text-green-700">
                          Optimized from 18,537 data points • 2.29 signals/day • 2:1 reward ratio
                        </p>
                      </div>
                    )}
                  </div>
                )}

                <div className="flex justify-end space-x-2 mt-6">
                  <Button variant="outline" onClick={() => setShowCreateForm(false)}>Cancel</Button>
                  <Button onClick={createBacktest} disabled={loading} className="bg-blue-600 hover:bg-blue-700">Start Simulation</Button>
                </div>
              </div>
            )}

            {backtests.length === 0 ? (
              <div className="text-center py-12 px-4 border-2 border-dashed rounded-xl border-gray-100">
                <BarChart3 className="h-12 w-12 text-gray-300 mx-auto mb-4" />
                <h3 className="text-lg font-medium text-gray-900">No results found</h3>
                <p className="text-gray-500 max-w-sm mx-auto">Create your first backtest to evaluate your trading strategies with historical data.</p>
              </div>
            ) : (
              <div className="space-y-3">
                {backtests.sort((a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime()).map((bt) => (
                  <div
                    key={bt.backtest_id}
                    className={`group relative flex items-center justify-between p-4 border rounded-xl transition-all hover:border-blue-300 cursor-pointer ${selectedBacktestId === bt.backtest_id ? 'border-blue-500 bg-blue-50/30' : 'bg-white'}`}
                    onClick={() => bt.status === 'completed' && fetchBacktestResults(bt.backtest_id)}
                  >
                    <div className="flex-1">
                      <div className="flex items-center space-x-2">
                        <h4 className="font-bold text-gray-900">{bt.name}</h4>
                        <Badge
                          variant={bt.status === 'completed' ? 'default' : bt.status === 'running' ? 'outline' : 'destructive'}
                          className={bt.status === 'completed' ? 'bg-green-100 text-green-800 border-none' : bt.status === 'running' ? 'bg-blue-100 text-blue-800 animate-pulse border-none' : ''}
                        >
                          {bt.status}
                        </Badge>
                        {bt.strategy_type === 'ProfitOptimizedVWAPStrategy' && (
                          <Badge className="bg-gradient-to-r from-green-100 to-blue-100 text-green-800 border-green-200 text-xs">
                            🚀 Optimized
                          </Badge>
                        )}
                      </div>
                      <div className="flex items-center space-x-4 mt-2 text-xs text-gray-500 font-medium tracking-tight">
                        <span className="flex items-center uppercase"><DollarSign className="h-3 w-3 mr-0.5" />{bt.symbol}</span>
                        <span className="flex items-center uppercase"><Calendar className="h-3 w-3 mr-0.5" />{bt.start_date} to {bt.end_date}</span>
                        <span className="flex items-center uppercase text-blue-600"><Target className="h-3 w-3 mr-0.5" />
                          {bt.strategy_type === 'ProfitOptimizedVWAPStrategy' ? 'Profit-Opt VWAP' :
                           bt.strategy_type === 'VWAPMeanReversionStrategy' ? 'Original VWAP' :
                           bt.strategy_type.replace('Strategy', '')}
                        </span>
                      </div>
                    </div>

                    <div className="flex items-center space-x-4">
                      {bt.total_return_pct != null && bt.status === 'completed' && (
                        <div className="text-right mr-2">
                          <div className={`text-sm font-bold ${bt.total_return_pct >= 0 ? 'text-green-600' : 'text-red-600'}`}>
                            {bt.total_return_pct >= 0 ? '+' : ''}{bt.total_return_pct.toFixed(1)}%
                          </div>
                          <div className="text-[10px] text-gray-400 uppercase font-bold tracking-tighter">Return</div>
                        </div>
                      )}
                      <ChevronRight className={`h-5 w-5 text-gray-300 group-hover:text-blue-400 transition-all ${selectedBacktestId === bt.backtest_id ? 'rotate-90 text-blue-500' : ''}`} />
                    </div>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>

        {/* Detailed Results Modal/View */}
        {detailedResult && (
          <Card className="lg:col-span-2 border-none shadow-sm h-fit sticky top-6">
            <CardHeader className="border-b pb-4 bg-gray-50/50 rounded-t-xl">
              <div className="flex items-center justify-between">
                <div>
                  <CardTitle className="text-2xl font-black text-gray-900">{detailedResult.name}</CardTitle>
                  <p className="text-sm text-gray-500 font-medium uppercase tracking-widest">{detailedResult.symbol} • {detailedResult.period}</p>
                </div>
                <Button variant="ghost" className="hover:bg-red-50 text-red-500 font-bold" onClick={() => { setDetailedResult(null); setSelectedBacktestId(null); }}>Close</Button>
              </div>
            </CardHeader>
            <CardContent className="pt-6">
              {/* Key Metrics */}
              <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-8">
                {[
                  { label: 'Total Return', value: `${(detailedResult.total_return_pct ?? 0) >= 0 ? '+' : ''}${(detailedResult.total_return_pct ?? 0).toFixed(2)}%`, sub: `$${((detailedResult.final_capital ?? 0) - (detailedResult.initial_capital ?? 0)).toFixed(0)} P&L`, color: (detailedResult.total_return_pct ?? 0) >= 0 ? 'text-green-600' : 'text-red-600' },
                  { label: 'Profit Factor', value: (detailedResult.profit_factor ?? 0).toFixed(2), sub: 'Ratio of Win/Loss', color: 'text-gray-900' },
                  { label: 'Win Rate', value: `${((detailedResult.win_rate ?? 0) * 100).toFixed(1)}%`, sub: `${detailedResult.winning_trades ?? 0} of ${detailedResult.total_trades ?? 0} trades`, color: 'text-gray-900' },
                  { label: 'Max Drawdown', value: `${(detailedResult.max_drawdown_pct ?? 0).toFixed(2)}%`, sub: 'Peak-to-valley risk', color: 'text-red-600' }
                ].map((m, i) => (
                  <div key={i} className="bg-gray-50 dark:bg-gray-900/40 p-4 rounded-xl border border-gray-100 group hover:border-blue-200 transition-all">
                    <p className="text-[10px] font-black uppercase text-gray-400 tracking-wider mb-1">{m.label}</p>
                    <p className={`text-xl font-black ${m.color}`}>{m.value}</p>
                    <p className="text-[10px] text-gray-500 font-medium mt-1">{m.sub}</p>
                  </div>
                ))}
              </div>

              {/* Detailed Breakdown */}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-8">
                <div className="space-y-4">
                  <h4 className="text-sm font-black uppercase tracking-widest text-gray-900 flex items-center"><Target className="h-4 w-4 mr-2 text-blue-500" /> Trade Performance</h4>
                  <div className="space-y-3">
                    <div className="flex justify-between items-center p-3 bg-white border border-gray-100 rounded-lg">
                      <span className="text-sm text-gray-500 font-medium">Avg. Winning Trade</span>
                      <span className="text-sm font-bold text-green-600">${(detailedResult.avg_win ?? 0).toFixed(2)}</span>
                    </div>
                    <div className="flex justify-between items-center p-3 bg-white border border-gray-100 rounded-lg">
                      <span className="text-sm text-gray-500 font-medium">Avg. Losing Trade</span>
                      <span className="text-sm font-bold text-red-600">-${Math.abs(detailedResult.avg_loss ?? 0).toFixed(2)}</span>
                    </div>
                    <div className="flex justify-between items-center p-3 bg-white border border-gray-100 rounded-lg">
                      <span className="text-sm text-gray-500 font-medium">Total Execution Costs</span>
                      <span className="text-sm font-bold text-gray-900">Calculated in P&L</span>
                    </div>
                  </div>
                </div>

                <div className="space-y-4">
                  <h4 className="text-sm font-black uppercase tracking-widest text-gray-900 flex items-center"><DollarSign className="h-4 w-4 mr-2 text-blue-500" /> Capital Summary</h4>
                  <div className="space-y-3">
                    <div className="flex justify-between items-center p-3 bg-white border border-gray-100 rounded-lg">
                      <span className="text-sm text-gray-500 font-medium">Initial Capital</span>
                      <span className="text-sm font-bold text-gray-900">${detailedResult.initial_capital.toLocaleString()}</span>
                    </div>
                    <div className="flex justify-between items-center p-3 bg-white border border-gray-100 rounded-lg">
                      <span className="text-sm text-gray-500 font-medium">Final Capital</span>
                      <span className="text-sm font-bold text-gray-900">${detailedResult.final_capital.toLocaleString()}</span>
                    </div>
                    <div className="flex justify-between items-center p-3 bg-white border border-gray-100 rounded-lg">
                      <span className="text-sm text-gray-500 font-medium">Risk-Adjusted Return (Sharpe)</span>
                      <span className="text-sm font-bold text-blue-600">{detailedResult.sharpe_ratio?.toFixed(2) || 'N/A'}</span>
                    </div>
                  </div>
                </div>
              </div>

              {/* Action */}
              <div className="mt-8 pt-6 border-t flex space-x-3">
                <Button className="flex-1 bg-gray-900 hover:bg-black font-bold h-12">Export Strategy Data</Button>
                <Button variant="outline" className="flex-1 font-bold h-12 border-2">Full Trade Log</Button>
              </div>
            </CardContent>
          </Card>
        )}
      </div>
    </div>
  );
}