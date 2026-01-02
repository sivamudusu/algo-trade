"use client";

import { useState, useEffect } from "react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Area,
  AreaChart
} from "recharts";
import {
  TrendingUp,
  TrendingDown,
  BarChart3,
  RefreshCw,
  Activity
} from "lucide-react";

interface MarketDataPoint {
  timestamp: string;
  symbol: string;
  timeframe: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
}

interface MarketDataWidgetProps {
  symbol?: string;
}

export function MarketDataWidget({ symbol = "RELIANCE.NS" }: MarketDataWidgetProps) {
  const [marketData, setMarketData] = useState<MarketDataPoint[]>([]);
  const [latestData, setLatestData] = useState<MarketDataPoint | null>(null);
  const [loading, setLoading] = useState(false);
  const [isLive, setIsLive] = useState(false);

  const fetchMarketData = async () => {
    setLoading(true);
    try {
      const response = await fetch(`http://localhost:8000/api/market-data/${symbol}?limit=50`);
      if (response.ok) {
        const data = await response.json();
        setMarketData(data.reverse()); // Reverse to get chronological order
        if (data.length > 0) {
          setLatestData(data[data.length - 1]);
        }
      }
    } catch (error) {
      console.error("Failed to fetch market data:", error);
    }
    setLoading(false);
  };

  const connectWebSocket = () => {
    try {
      const ws = new WebSocket(`ws://localhost:8000/ws/market-data/${symbol}`);

      ws.onopen = () => {
        setIsLive(true);
        console.log("Market data WebSocket connected");
      };

      ws.onmessage = (event) => {
        const message = JSON.parse(event.data);
        if (message.type === "market_data_update") {
          const newData = message.data;
          setLatestData(newData);

          // Update the chart data
          setMarketData(prev => {
            const updated = [...prev, newData].slice(-50); // Keep last 50 points
            return updated;
          });
        }
      };

      ws.onclose = () => {
        setIsLive(false);
        console.log("Market data WebSocket disconnected");
      };

      ws.onerror = (error) => {
        console.error("WebSocket error:", error);
        setIsLive(false);
      };

      return ws;
    } catch (error) {
      console.error("Failed to connect WebSocket:", error);
      return null;
    }
  };

  useEffect(() => {
    fetchMarketData();

    // Try to connect WebSocket for live data
    const ws = connectWebSocket();

    return () => {
      if (ws) {
        ws.close();
      }
    };
  }, [symbol]);

  const formatPrice = (price: number) => {
    return new Intl.NumberFormat('en-US', {
      style: 'currency',
      currency: 'USD',
      minimumFractionDigits: 2
    }).format(price);
  };

  const formatVolume = (volume: number) => {
    if (volume >= 1000000) {
      return `${(volume / 1000000).toFixed(1)}M`;
    } else if (volume >= 1000) {
      return `${(volume / 1000).toFixed(1)}K`;
    }
    return volume.toString();
  };

  const getPriceChange = () => {
    if (marketData.length < 2) return { change: 0, percentage: 0 };

    const current = marketData[marketData.length - 1];
    const previous = marketData[marketData.length - 2];

    const change = current.close - previous.close;
    const percentage = (change / previous.close) * 100;

    return { change, percentage };
  };

  const priceChange = getPriceChange();
  const isPositive = priceChange.change >= 0;

  // Prepare chart data
  const chartData = marketData.map((point, index) => ({
    index,
    price: point.close,
    volume: point.volume,
    time: new Date(point.timestamp).toLocaleTimeString()
  }));

  return (
    <Card>
      <CardHeader className="flex flex-row items-center justify-between">
        <div>
          <CardTitle className="flex items-center space-x-2">
            <BarChart3 className="h-5 w-5" />
            <span>{symbol}</span>
          </CardTitle>
          <div className="flex items-center space-x-2 mt-1">
            {isLive ? (
              <Badge className="bg-green-100 text-green-800">
                <Activity className="h-3 w-3 mr-1" />
                Live
              </Badge>
            ) : (
              <Badge variant="secondary">Historical</Badge>
            )}
          </div>
        </div>
        <Button
          variant="outline"
          size="sm"
          onClick={fetchMarketData}
          disabled={loading}
        >
          <RefreshCw className={`h-4 w-4 mr-1 ${loading ? 'animate-spin' : ''}`} />
          Refresh
        </Button>
      </CardHeader>

      <CardContent className="space-y-4">
        {/* Current Price */}
        {latestData && (
          <div className="grid grid-cols-2 gap-4">
            <div>
              <div className="text-sm text-gray-500">Current Price</div>
              <div className="text-2xl font-bold">
                {formatPrice(latestData.close)}
              </div>
            </div>
            <div>
              <div className="text-sm text-gray-500">Change</div>
              <div className={`text-lg font-semibold flex items-center ${
                isPositive ? 'text-green-600' : 'text-red-600'
              }`}>
                {isPositive ? (
                  <TrendingUp className="h-4 w-4 mr-1" />
                ) : (
                  <TrendingDown className="h-4 w-4 mr-1" />
                )}
                {formatPrice(Math.abs(priceChange.change))} ({Math.abs(priceChange.percentage).toFixed(2)}%)
              </div>
            </div>
          </div>
        )}

        {/* OHLCV Data */}
        {latestData && (
          <div className="grid grid-cols-4 gap-2 p-3 bg-gray-50 dark:bg-gray-800 rounded-lg">
            <div className="text-center">
              <div className="text-xs text-gray-500">Open</div>
              <div className="text-sm font-medium">{formatPrice(latestData.open)}</div>
            </div>
            <div className="text-center">
              <div className="text-xs text-gray-500">High</div>
              <div className="text-sm font-medium text-green-600">{formatPrice(latestData.high)}</div>
            </div>
            <div className="text-center">
              <div className="text-xs text-gray-500">Low</div>
              <div className="text-sm font-medium text-red-600">{formatPrice(latestData.low)}</div>
            </div>
            <div className="text-center">
              <div className="text-xs text-gray-500">Volume</div>
              <div className="text-sm font-medium">{formatVolume(latestData.volume)}</div>
            </div>
          </div>
        )}

        {/* Price Chart */}
        {chartData.length > 0 && (
          <div className="h-48">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
                <XAxis
                  dataKey="index"
                  tick={false}
                  axisLine={false}
                />
                <YAxis
                  domain={['dataMin', 'dataMax']}
                  tick={{ fontSize: 12 }}
                  axisLine={false}
                  tickLine={false}
                />
                <Tooltip
                  labelFormatter={(value) => `Point ${value}`}
                  formatter={(value: number) => [formatPrice(value), 'Price']}
                />
                <Area
                  type="monotone"
                  dataKey="price"
                  stroke={isPositive ? "#059669" : "#DC2626"}
                  fill={isPositive ? "#10B981" : "#EF4444"}
                  fillOpacity={0.1}
                  strokeWidth={2}
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        )}

        {/* No Data State */}
        {chartData.length === 0 && !loading && (
          <div className="text-center py-8 text-gray-500">
            <BarChart3 className="h-12 w-12 mx-auto mb-2 opacity-50" />
            <div>No market data available</div>
            <div className="text-sm">Check if the backend services are running</div>
          </div>
        )}

        {/* Loading State */}
        {loading && (
          <div className="text-center py-8">
            <RefreshCw className="h-6 w-6 animate-spin mx-auto mb-2" />
            <div className="text-gray-500">Loading market data...</div>
          </div>
        )}

        {/* Last Update */}
        {latestData && (
          <div className="text-center text-xs text-gray-500 border-t pt-2">
            Last update: {new Date(latestData.timestamp).toLocaleString()}
          </div>
        )}
      </CardContent>
    </Card>
  );
}