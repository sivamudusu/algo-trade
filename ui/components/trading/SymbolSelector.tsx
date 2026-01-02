"use client";

import { useState, useEffect } from "react";
import { Select } from "@/components/ui/select";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { TrendingUp, BarChart3, Building2, Laptop } from "lucide-react";

interface SymbolInfo {
  symbol: string;
  name: string;
  type: "INDEX" | "EQUITY";
  sector?: string;
}

interface SymbolSelectorProps {
  selectedSymbol: string;
  onSymbolChange: (symbol: string) => void;
  className?: string;
}

export function SymbolSelector({ selectedSymbol, onSymbolChange, className }: SymbolSelectorProps) {
  const [symbols, setSymbols] = useState<SymbolInfo[]>([]);
  const [loading, setLoading] = useState(false);

  // Hardcoded symbol list based on our enhanced Upstox provider
  const symbolList: SymbolInfo[] = [
    { symbol: "NIFTY50", name: "NIFTY 50 Index", type: "INDEX" },
    { symbol: "RELIANCE", name: "Reliance Industries", type: "EQUITY", sector: "Energy" },
    { symbol: "TCS", name: "Tata Consultancy Services", type: "EQUITY", sector: "IT" },
    { symbol: "HDFCBANK", name: "HDFC Bank", type: "EQUITY", sector: "Banking" },
    { symbol: "INFY", name: "Infosys", type: "EQUITY", sector: "IT" },
    { symbol: "SBIN", name: "State Bank of India", type: "EQUITY", sector: "Banking" },
    { symbol: "ICICIBANK", name: "ICICI Bank", type: "EQUITY", sector: "Banking" },
    { symbol: "HINDUNILVR", name: "Hindustan Unilever", type: "EQUITY", sector: "FMCG" },
    { symbol: "BHARTIARTL", name: "Bharti Airtel", type: "EQUITY", sector: "Telecom" },
    { symbol: "ITC", name: "ITC Limited", type: "EQUITY", sector: "FMCG" },
    { symbol: "KOTAKBANK", name: "Kotak Mahindra Bank", type: "EQUITY", sector: "Banking" },
    { symbol: "ASIANPAINT", name: "Asian Paints", type: "EQUITY", sector: "Paints" },
    { symbol: "MARUTI", name: "Maruti Suzuki", type: "EQUITY", sector: "Auto" },
    { symbol: "LT", name: "Larsen & Toubro", type: "EQUITY", sector: "Engineering" },
    { symbol: "AXISBANK", name: "Axis Bank", type: "EQUITY", sector: "Banking" },
    { symbol: "WIPRO", name: "Wipro", type: "EQUITY", sector: "IT" }
  ];

  useEffect(() => {
    setSymbols(symbolList);
  }, []);

  const getSymbolIcon = (type: string) => {
    switch (type) {
      case "INDEX":
        return <TrendingUp className="h-4 w-4" />;
      case "EQUITY":
        return <Building2 className="h-4 w-4" />;
      default:
        return <BarChart3 className="h-4 w-4" />;
    }
  };

  const getTypeColor = (type: string) => {
    switch (type) {
      case "INDEX":
        return "bg-purple-100 text-purple-800";
      case "EQUITY":
        return "bg-blue-100 text-blue-800";
      default:
        return "bg-gray-100 text-gray-800";
    }
  };

  const getSectorIcon = (sector: string) => {
    switch (sector) {
      case "IT":
        return <Laptop className="h-3 w-3" />;
      case "Banking":
        return <Building2 className="h-3 w-3" />;
      default:
        return null;
    }
  };

  const selectedSymbolInfo = symbols.find(s => s.symbol === selectedSymbol);

  return (
    <Card className={className}>
      <CardHeader className="pb-3">
        <CardTitle className="flex items-center space-x-2 text-sm">
          <BarChart3 className="h-4 w-4" />
          <span>Symbol Selection</span>
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        {/* Symbol Dropdown */}
        <div>
          <label className="block text-xs font-medium text-gray-600 mb-2">
            Choose Trading Symbol
          </label>
          <Select
            value={selectedSymbol}
            onChange={(e) => onSymbolChange(e.target.value)}
            className="w-full"
          >
            <option value="">Select a symbol...</option>

            {/* Index section */}
            <optgroup label="Indices">
              {symbols.filter(s => s.type === "INDEX").map((symbol) => (
                <option key={symbol.symbol} value={symbol.symbol}>
                  {symbol.symbol} - {symbol.name}
                </option>
              ))}
            </optgroup>

            {/* Banking section */}
            <optgroup label="Banking">
              {symbols.filter(s => s.sector === "Banking").map((symbol) => (
                <option key={symbol.symbol} value={symbol.symbol}>
                  {symbol.symbol} - {symbol.name}
                </option>
              ))}
            </optgroup>

            {/* IT section */}
            <optgroup label="Information Technology">
              {symbols.filter(s => s.sector === "IT").map((symbol) => (
                <option key={symbol.symbol} value={symbol.symbol}>
                  {symbol.symbol} - {symbol.name}
                </option>
              ))}
            </optgroup>

            {/* Other sectors */}
            <optgroup label="Other Sectors">
              {symbols.filter(s => s.type === "EQUITY" && !["Banking", "IT"].includes(s.sector || "")).map((symbol) => (
                <option key={symbol.symbol} value={symbol.symbol}>
                  {symbol.symbol} - {symbol.name}
                </option>
              ))}
            </optgroup>
          </Select>
        </div>

        {/* Selected Symbol Info */}
        {selectedSymbolInfo && (
          <div className="p-3 bg-gray-50 dark:bg-gray-800 rounded-lg space-y-2">
            <div className="flex items-center justify-between">
              <div className="flex items-center space-x-2">
                {getSymbolIcon(selectedSymbolInfo.type)}
                <span className="font-medium">{selectedSymbolInfo.symbol}</span>
              </div>
              <Badge className={getTypeColor(selectedSymbolInfo.type)}>
                {selectedSymbolInfo.type}
              </Badge>
            </div>

            <div className="text-xs text-gray-600 dark:text-gray-300">
              {selectedSymbolInfo.name}
            </div>

            {selectedSymbolInfo.sector && (
              <div className="flex items-center space-x-1 text-xs text-gray-500">
                {getSectorIcon(selectedSymbolInfo.sector)}
                <span>{selectedSymbolInfo.sector} Sector</span>
              </div>
            )}
          </div>
        )}

        {/* Quick Symbol Buttons */}
        <div>
          <div className="text-xs font-medium text-gray-600 mb-2">Quick Select</div>
          <div className="grid grid-cols-3 gap-2">
            <button
              onClick={() => onSymbolChange("NIFTY50")}
              className={`p-2 text-xs rounded border transition-colors ${
                selectedSymbol === "NIFTY50"
                  ? "bg-purple-100 border-purple-300 text-purple-700"
                  : "bg-gray-50 border-gray-200 hover:bg-gray-100"
              }`}
            >
              NIFTY50
            </button>
            <button
              onClick={() => onSymbolChange("RELIANCE")}
              className={`p-2 text-xs rounded border transition-colors ${
                selectedSymbol === "RELIANCE"
                  ? "bg-blue-100 border-blue-300 text-blue-700"
                  : "bg-gray-50 border-gray-200 hover:bg-gray-100"
              }`}
            >
              RELIANCE
            </button>
            <button
              onClick={() => onSymbolChange("TCS")}
              className={`p-2 text-xs rounded border transition-colors ${
                selectedSymbol === "TCS"
                  ? "bg-blue-100 border-blue-300 text-blue-700"
                  : "bg-gray-50 border-gray-200 hover:bg-gray-100"
              }`}
            >
              TCS
            </button>
          </div>
        </div>

        {/* Stats */}
        <div className="text-xs text-gray-500 text-center pt-2 border-t">
          {symbols.length} symbols available • {symbols.filter(s => s.type === "INDEX").length} indices • {symbols.filter(s => s.type === "EQUITY").length} stocks
        </div>
      </CardContent>
    </Card>
  );
}