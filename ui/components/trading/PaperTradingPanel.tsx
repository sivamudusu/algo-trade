"use client";

import { useState, useEffect } from "react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Alert, AlertDescription } from "@/components/ui/alert";
import {
  PlayCircle,
  StopCircle,
  PauseCircle,
  Settings,
  RefreshCw,
  Plus
} from "lucide-react";

interface PaperTradingPanelProps {
  apiStatus: string;
  selectedSymbol?: string;
}

interface Session {
  session_id: string;
  session_name: string;
  symbol: string;
  initial_capital: number;
  strategy_type: string;
  is_running: boolean;
  created_at: string;
}

export function PaperTradingPanel({ apiStatus, selectedSymbol = "NIFTY50" }: PaperTradingPanelProps) {
  const [sessions, setSessions] = useState<Session[]>([]);
  const [loading, setLoading] = useState(false);
  const [showCreateForm, setShowCreateForm] = useState(false);
  const [newSession, setNewSession] = useState({
    symbol: selectedSymbol,
    initial_capital: 100000,
    strategy_type: "VWAPMeanReversionStrategy",
    session_name: ""
  });

  useEffect(() => {
    if (apiStatus === "online") {
      fetchSessions();
    }
  }, [apiStatus]);

  // Update symbol when selectedSymbol changes
  useEffect(() => {
    setNewSession(prev => ({
      ...prev,
      symbol: selectedSymbol
    }));
  }, [selectedSymbol]);

  const fetchSessions = async () => {
    try {
      const response = await fetch("http://localhost:8000/api/sessions/");
      if (response.ok) {
        const data = await response.json();
        setSessions(data);
      }
    } catch (error) {
      console.error("Failed to fetch sessions:", error);
    }
  };

  const createSession = async () => {
    setLoading(true);
    try {
      const response = await fetch("http://localhost:8000/api/sessions/", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(newSession)
      });

      if (response.ok) {
        const session = await response.json();
        setSessions([...sessions, session]);
        setShowCreateForm(false);
        setNewSession({
          symbol: "RELIANCE.NS",
          initial_capital: 100000,
          strategy_type: "VWAPMeanReversionStrategy",
          session_name: ""
        });
      }
    } catch (error) {
      console.error("Failed to create session:", error);
    }
    setLoading(false);
  };

  const startSession = async (sessionId: string) => {
    try {
      const response = await fetch(`http://localhost:8000/api/sessions/${sessionId}/start`, {
        method: "POST"
      });
      if (response.ok) {
        fetchSessions(); // Refresh sessions list
      }
    } catch (error) {
      console.error("Failed to start session:", error);
    }
  };

  const stopSession = async (sessionId: string) => {
    try {
      const response = await fetch(`http://localhost:8000/api/sessions/${sessionId}/stop`, {
        method: "POST"
      });
      if (response.ok) {
        fetchSessions(); // Refresh sessions list
      }
    } catch (error) {
      console.error("Failed to stop session:", error);
    }
  };

  if (apiStatus !== "online") {
    return (
      <Card>
        <CardHeader>
          <CardTitle>Paper Trading</CardTitle>
        </CardHeader>
        <CardContent>
          <Alert>
            <AlertDescription>
              Paper Trading API is offline. Please start the backend service.
            </AlertDescription>
          </Alert>
        </CardContent>
      </Card>
    );
  }

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <CardTitle>Paper Trading Sessions</CardTitle>
          <div className="flex items-center space-x-2">
            <Button
              variant="outline"
              size="sm"
              onClick={fetchSessions}
            >
              <RefreshCw className="h-4 w-4 mr-1" />
              Refresh
            </Button>
            <Button
              size="sm"
              onClick={() => setShowCreateForm(true)}
            >
              <Plus className="h-4 w-4 mr-1" />
              New Session
            </Button>
          </div>
        </CardHeader>
        <CardContent>
          {showCreateForm && (
            <div className="mb-6 p-4 border rounded-lg bg-gray-50 dark:bg-gray-800">
              <h3 className="text-lg font-medium mb-4">Create New Session</h3>
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="text-sm font-medium">Session Name</label>
                  <Input
                    value={newSession.session_name}
                    onChange={(e) => setNewSession({
                      ...newSession,
                      session_name: e.target.value
                    })}
                    placeholder="My Trading Session"
                  />
                </div>
                <div>
                  <label className="text-sm font-medium">Symbol</label>
                  <Input
                    value={newSession.symbol}
                    onChange={(e) => setNewSession({
                      ...newSession,
                      symbol: e.target.value
                    })}
                  />
                </div>
                <div>
                  <label className="text-sm font-medium">Initial Capital</label>
                  <Input
                    type="number"
                    value={newSession.initial_capital}
                    onChange={(e) => setNewSession({
                      ...newSession,
                      initial_capital: Number(e.target.value)
                    })}
                  />
                </div>
                <div>
                  <label className="text-sm font-medium">Strategy</label>
                  <select
                    className="w-full p-2 border rounded-md"
                    value={newSession.strategy_type}
                    onChange={(e) => setNewSession({
                      ...newSession,
                      strategy_type: e.target.value
                    })}
                  >
                    <option value="VWAPMeanReversionStrategy">VWAP Mean Reversion</option>
                    <option value="SimpleMovingAverageStrategy">Simple Moving Average</option>
                    <option value="RSIStrategy">RSI Strategy</option>
                  </select>
                </div>
              </div>
              <div className="flex justify-end space-x-2 mt-4">
                <Button
                  variant="outline"
                  onClick={() => setShowCreateForm(false)}
                >
                  Cancel
                </Button>
                <Button
                  onClick={createSession}
                  disabled={loading}
                >
                  Create Session
                </Button>
              </div>
            </div>
          )}

          {sessions.length === 0 ? (
            <div className="text-center py-8 text-gray-500">
              No active sessions. Create a new session to get started.
            </div>
          ) : (
            <div className="space-y-4">
              {sessions.map((session) => (
                <div
                  key={session.session_id}
                  className="flex items-center justify-between p-4 border rounded-lg"
                >
                  <div className="flex-1">
                    <div className="flex items-center space-x-2">
                      <h3 className="font-medium">{session.session_name}</h3>
                      <Badge variant={session.is_running ? "default" : "secondary"}>
                        {session.is_running ? "Running" : "Stopped"}
                      </Badge>
                    </div>
                    <div className="text-sm text-gray-600 dark:text-gray-400 mt-1">
                      {session.symbol} • ${session.initial_capital.toLocaleString()} • {session.strategy_type}
                    </div>
                  </div>
                  <div className="flex items-center space-x-2">
                    {session.is_running ? (
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={() => stopSession(session.session_id)}
                      >
                        <StopCircle className="h-4 w-4 mr-1" />
                        Stop
                      </Button>
                    ) : (
                      <Button
                        size="sm"
                        onClick={() => startSession(session.session_id)}
                      >
                        <PlayCircle className="h-4 w-4 mr-1" />
                        Start
                      </Button>
                    )}
                    <Button variant="outline" size="sm">
                      <Settings className="h-4 w-4" />
                    </Button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}