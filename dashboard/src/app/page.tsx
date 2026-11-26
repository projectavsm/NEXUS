"use client";

import React, { useEffect, useState, useRef } from "react";
import {
  Activity,
  Wifi,
  WifiOff,
  ShieldAlert,
  ShieldCheck,
  AlertTriangle,
  Gauge,
  Terminal,
  RotateCcw,
  Octagon,
  ArrowUp,
  ArrowLeft,
  ArrowRight,
  Square,
  Radio,
  Sliders,
  ChevronDown,
  ChevronUp,
} from "lucide-react";
import {
  ResponsiveContainer,
  LineChart,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  BarChart,
  Bar,
  Cell,
} from "recharts";

interface ESP32Status {
  online: boolean;
  ip: string;
  latency_ms: number;
  watchdog_ok: boolean;
  dist_cm: number | null;
  emergency_brake: boolean;
}

interface TelemetryFrame {
  timestamp: number;
  mode: string;
  sample_rate: number;
  waveform: number[];
  artifact_rejected: boolean;
  fft_freqs: number[];
  fft_psd: number[];
  arf: number;
  threshold: number;
  hold_sec: number;
  state: string;
  menu_highlighted: string;
  menu_locked: string | null;
  esp32: ESP32Status;
  packet_log: string[];
}

const DEFAULT_FRAME: TelemetryFrame = {
  timestamp: Date.now() / 1000,
  mode: "SIMULATION",
  sample_rate: 250,
  waveform: new Array(128).fill(0),
  artifact_rejected: false,
  fft_freqs: [2, 4, 6, 8, 10, 12, 14, 16, 18, 20, 22, 24, 26, 28, 30],
  fft_psd: [10, 12, 15, 60, 180, 55, 14, 11, 8, 7, 5, 4, 3, 2, 2],
  arf: 0.05,
  threshold: 0.35,
  hold_sec: 0.0,
  state: "FOCUS",
  menu_highlighted: "FORWARD",
  menu_locked: null,
  esp32: {
    online: false,
    ip: "192.168.4.1",
    latency_ms: 0,
    watchdog_ok: true,
    dist_cm: null,
    emergency_brake: false,
  },
  packet_log: ["System initializing... connecting to telemetry websocket..."],
};

export default function DashboardPage() {
  const [telemetry, setTelemetry] = useState<TelemetryFrame>(DEFAULT_FRAME);
  const [connected, setConnected] = useState<boolean>(false);
  const [isCalibrating, setIsCalibrating] = useState<boolean>(false);
  const [eStopMessage, setEStopMessage] = useState<string | null>(null);
  const [activeMobileChart, setActiveMobileChart] = useState<"waveform" | "fft">("waveform");
  const [isPacketLogOpen, setIsPacketLogOpen] = useState<boolean>(true);

  const terminalBottomRef = useRef<HTMLDivElement>(null);
  const wsRef = useRef<WebSocket | null>(null);

  // Auto-reconnecting WebSocket
  useEffect(() => {
    let reconnectTimer: NodeJS.Timeout;

    const connectWs = () => {
      const hostname = typeof window !== "undefined" ? window.location.hostname || "localhost" : "localhost";
      const wsUrl = `ws://${hostname}:8000/ws`;

      try {
        const ws = new WebSocket(wsUrl);
        wsRef.current = ws;

        ws.onopen = () => {
          setConnected(true);
        };

        ws.onmessage = (event) => {
          try {
            const data: TelemetryFrame = JSON.parse(event.data);
            setTelemetry(data);
          } catch {
            // Ignored if non-json
          }
        };

        ws.onclose = () => {
          setConnected(false);
          reconnectTimer = setTimeout(connectWs, 1500);
        };

        ws.onerror = () => {
          ws.close();
        };
      } catch {
        reconnectTimer = setTimeout(connectWs, 2000);
      }
    };

    connectWs();

    return () => {
      clearTimeout(reconnectTimer);
      if (wsRef.current) {
        wsRef.current.close();
      }
    };
  }, []);

  // Auto-scroll packet terminal to bottom when open
  useEffect(() => {
    if (isPacketLogOpen) {
      terminalBottomRef.current?.scrollIntoView({ behavior: "smooth" });
    }
  }, [telemetry.packet_log, isPacketLogOpen]);

  // API Callbacks
  const getApiUrl = (endpoint: string) => {
    const hostname = typeof window !== "undefined" ? window.location.hostname || "localhost" : "localhost";
    const port = typeof window !== "undefined" && window.location.port === "8000" ? "" : ":8000";
    return `http://${hostname}${port}${endpoint}`;
  };

  const triggerCalibrate = async () => {
    setIsCalibrating(true);
    try {
      await fetch(getApiUrl("/api/calibrate"), { method: "POST" });
    } catch (e) {
      console.error("Calibration request failed", e);
    } finally {
      setTimeout(() => setIsCalibrating(false), 3200);
    }
  };

  const triggerEStop = async () => {
    try {
      await fetch(getApiUrl("/api/estop"), { method: "POST" });
      setEStopMessage("EMERGENCY STOP SENT");
      setTimeout(() => setEStopMessage(null), 3000);
    } catch (e) {
      console.error("E-Stop request failed", e);
    }
  };

  // Prepare chart data
  const waveformChartData = telemetry.waveform.map((val, idx) => ({
    sample: idx,
    voltage: val,
  }));

  const fftChartData = telemetry.fft_freqs.map((freq, idx) => ({
    freq: `${freq}Hz`,
    freqVal: freq,
    psd: telemetry.fft_psd[idx] || 0,
    isAlpha: freq >= 8 && freq <= 12,
  }));

  const holdProgress = Math.min(100, Math.max(0, (telemetry.hold_sec / 2.0) * 100));
  const isAlphaActive = telemetry.arf >= telemetry.threshold;

  return (
    <main className="min-h-screen bg-[#1a252f] text-[#ecf0f1] p-3 sm:p-5 lg:p-6 space-y-3 sm:space-y-4 overflow-x-hidden">
      {/* 1. Sticky Mobile-Friendly Header & Quick Controls */}
      <header className="sticky top-0 z-30 backdrop-blur-md bg-[#1a252f]/92 pb-2.5 pt-1 border-b border-[#34495e] -mx-3 sm:-mx-5 lg:-mx-6 px-3 sm:px-5 lg:px-6 space-y-2.5">
        <div className="flex items-center justify-between gap-2 min-w-0">
          <div className="flex items-center gap-2.5 min-w-0">
            <div className="p-1.5 rounded-lg bg-[#2c3e50] border border-[#415b76] shrink-0">
              <Activity className="w-5 h-5 text-[#7ba05b]" />
            </div>
            <div className="min-w-0 truncate">
              <h1 className="text-base sm:text-lg font-bold tracking-wider uppercase text-[#ecf0f1] flex items-center gap-1.5 truncate">
                <span>NEXUS</span>
                <span className="hidden xs:inline text-xs font-normal text-[#bdc3c7]">Workbench</span>
                <span className="text-[10px] px-1.5 py-0.5 rounded font-mono font-normal bg-[#2c3e50] text-[#7ba05b] border border-[#7ba05b]/40 shrink-0">
                  Pi5
                </span>
              </h1>
            </div>
          </div>

          {/* Quick Action Buttons (Reachable on Mobile Header) */}
          <div className="flex items-center gap-2 shrink-0">
            <button
              onClick={triggerCalibrate}
              disabled={isCalibrating}
              className={`px-2.5 py-1.5 rounded-lg text-xs font-semibold uppercase tracking-wider flex items-center gap-1.5 border transition shrink-0 ${
                isCalibrating
                  ? "bg-[#34495e] border-[#415b76] text-[#bdc3c7]"
                  : "bg-[#2d5a4a] hover:bg-[#356a57] border-[#7ba05b] text-white shadow-sm"
              }`}
              title="Trigger 3-second eyes-closed calibration"
            >
              <RotateCcw className={`w-3.5 h-3.5 ${isCalibrating ? "animate-spin" : ""}`} />
              <span className="hidden sm:inline">Calibrate (3s)</span>
              <span className="sm:hidden">Calib</span>
            </button>

            <button
              onClick={triggerEStop}
              className="px-3 py-1.5 rounded-lg text-xs font-bold uppercase tracking-wider flex items-center gap-1.5 bg-[#e74c3c] hover:bg-[#c0392b] text-white shadow-md border border-red-400 active:scale-95 transition shrink-0"
              title="Emergency Stop"
            >
              <Octagon className="w-3.5 h-3.5 fill-white text-[#e74c3c]" />
              <span>E-STOP</span>
            </button>
          </div>
        </div>

        {/* Wrapping Health & Connection Status Pills */}
        <div className="flex flex-wrap items-center gap-1.5 sm:gap-2 text-[11px] font-mono min-w-0">
          {/* WebSocket Status */}
          <div
            className={`flex items-center gap-1.5 px-2.5 py-1 rounded-full border shrink-0 ${
              connected
                ? "bg-[#2d5a4a]/40 border-[#7ba05b] text-[#7ba05b]"
                : "bg-[#3b1e22] border-[#e74c3c] text-[#e74c3c]"
            }`}
          >
            <span
              className={`w-1.5 h-1.5 rounded-full ${
                connected ? "bg-[#7ba05b] animate-ping" : "bg-[#e74c3c]"
              }`}
            />
            <span>{connected ? "LIVE WS" : "RECONNECTING"}</span>
          </div>

          {/* Mode Pill */}
          <div className="flex items-center gap-1 px-2.5 py-1 rounded-full bg-[#2c3e50] border border-[#415b76] text-[#ecf0f1] shrink-0">
            <Radio className="w-3 h-3 text-[#7ba05b]" />
            <span className="text-[#bdc3c7]">Mode:</span>
            <span className="font-bold">{telemetry.mode.includes("LIVE") ? "LIVE ADS1115" : "SIM"}</span>
            <span className="text-[10px] text-[#bdc3c7]">({telemetry.sample_rate}Hz)</span>
          </div>

          {/* ESP32 Status */}
          <div
            className={`flex items-center gap-1 px-2.5 py-1 rounded-full border shrink-0 ${
              telemetry.esp32.online
                ? "bg-[#2d5a4a]/30 border-[#7ba05b]/60 text-[#7ba05b]"
                : "bg-[#34495e] border-[#415b76] text-[#bdc3c7]"
            }`}
          >
            {telemetry.esp32.online ? <Wifi className="w-3 h-3" /> : <WifiOff className="w-3 h-3" />}
            <span>ESP32:</span>
            <span className="font-bold">{telemetry.esp32.online ? "ONLINE" : "MOCK"}</span>
            {telemetry.esp32.latency_ms > 0 && <span>({telemetry.esp32.latency_ms}ms)</span>}
          </div>

          {/* HC-SR04 Brake Distance */}
          <div
            className={`flex items-center gap-1 px-2.5 py-1 rounded-full border shrink-0 ${
              telemetry.esp32.emergency_brake
                ? "bg-[#e74c3c] border-white text-white font-bold animate-pulse"
                : "bg-[#2c3e50] border-[#415b76] text-[#bdc3c7]"
            }`}
          >
            <ShieldAlert className="w-3 h-3" />
            <span>Sonar:</span>
            <span className="text-[#ecf0f1] font-bold">
              {telemetry.esp32.dist_cm !== null ? `${telemetry.esp32.dist_cm}cm` : "Clear"}
            </span>
          </div>

          {/* Watchdog status */}
          <div className="hidden sm:flex items-center gap-1 px-2.5 py-1 rounded-full bg-[#2c3e50] border border-[#415b76] text-[#bdc3c7] shrink-0">
            <ShieldCheck className="w-3 h-3 text-[#7ba05b]" />
            <span>1s Watchdog:</span>
            <span className="text-[#7ba05b] font-bold">OK</span>
          </div>
        </div>
      </header>

      {/* Emergency Obstacle Alert Banner */}
      {telemetry.esp32.emergency_brake && (
        <div className="bg-[#e74c3c] text-white p-2.5 sm:p-3 rounded-lg flex flex-col sm:flex-row items-start sm:items-center justify-between gap-2 font-bold animate-pulse shadow-lg text-xs sm:text-sm">
          <div className="flex items-center gap-2">
            <AlertTriangle className="w-5 h-5 shrink-0" />
            <span>EMERGENCY BRAKE (&lt;20 cm): Obstacle in path! FORWARD blocked.</span>
          </div>
          <button
            onClick={triggerEStop}
            className="bg-black/30 hover:bg-black/50 text-white text-xs uppercase px-2.5 py-1 rounded self-end sm:self-auto"
          >
            Acknowledge &amp; Stop
          </button>
        </div>
      )}

      {/* Confirmation feedback on E-Stop */}
      {eStopMessage && (
        <div className="bg-[#e74c3c]/20 border border-[#e74c3c] text-[#e74c3c] p-2 rounded text-xs font-mono font-bold text-center animate-pulse">
          {eStopMessage}
        </div>
      )}

      {/* 2. De-congested Real-Time Charts (Waveform + FFT) */}
      <section className="space-y-2 min-w-0">
        {/* Mobile Segmented Tab Switcher */}
        <div className="md:hidden flex bg-[#2c3e50] p-1 rounded-lg border border-[#415b76]">
          <button
            onClick={() => setActiveMobileChart("waveform")}
            className={`flex-1 py-1.5 px-3 rounded-md text-xs font-bold uppercase tracking-wider flex items-center justify-center gap-1.5 transition ${
              activeMobileChart === "waveform"
                ? "bg-[#34495e] text-[#ecf0f1] shadow border border-[#415b76]"
                : "text-[#bdc3c7] hover:text-white"
            }`}
          >
            <Activity className="w-3.5 h-3.5 text-[#7ba05b]" />
            <span>EEG Waveform</span>
          </button>
          <button
            onClick={() => setActiveMobileChart("fft")}
            className={`flex-1 py-1.5 px-3 rounded-md text-xs font-bold uppercase tracking-wider flex items-center justify-center gap-1.5 transition ${
              activeMobileChart === "fft"
                ? "bg-[#34495e] text-[#ecf0f1] shadow border border-[#415b76]"
                : "text-[#bdc3c7] hover:text-white"
            }`}
          >
            <Sliders className="w-3.5 h-3.5 text-[#7ba05b]" />
            <span>FFT (0–30 Hz)</span>
          </button>
        </div>

        {/* Charts Container: Responsive Grid */}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3 sm:gap-4 min-w-0">
          {/* Chart 1: Time-Domain Waveform */}
          <div
            className={`bg-[#2c3e50] p-3 sm:p-4 rounded-xl border border-[#415b76] flex flex-col justify-between min-w-0 ${
              activeMobileChart === "waveform" ? "block" : "hidden md:flex"
            }`}
          >
            <div className="flex items-center justify-between pb-2 border-b border-[#415b76]/60 gap-2 min-w-0">
              <div className="flex items-center gap-2 min-w-0 truncate">
                <Activity className="w-4 h-4 text-[#7ba05b] shrink-0" />
                <h2 className="text-xs sm:text-sm font-bold uppercase tracking-wider text-[#ecf0f1] truncate">
                  EEG Waveform (256-Sample Frame)
                </h2>
              </div>
              {telemetry.artifact_rejected && (
                <span className="flex items-center gap-1 px-2 py-0.5 rounded bg-[#e74c3c] text-white text-[10px] sm:text-xs font-bold animate-pulse shrink-0">
                  <AlertTriangle className="w-3 h-3" />
                  <span>ARTIFACT (&gt;3σ)</span>
                </span>
              )}
            </div>

            <div className="h-[240px] md:h-[280px] w-full bg-[#1a252f] rounded-lg p-1.5 mt-2.5 border border-[#415b76]/40 min-w-0">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart
                  data={waveformChartData}
                  margin={{ top: 8, right: 8, left: -18, bottom: 0 }}
                >
                  <XAxis dataKey="sample" hide />
                  <YAxis
                    domain={[-15, 15]}
                    tick={{ fill: "#bdc3c7", fontSize: 10 }}
                    stroke="#415b76"
                  />
                  <Tooltip
                    contentStyle={{ backgroundColor: "#2c3e50", borderColor: "#415b76", fontSize: 11 }}
                    labelStyle={{ color: "#bdc3c7" }}
                  />
                  <Line
                    type="monotone"
                    dataKey="voltage"
                    stroke={telemetry.artifact_rejected ? "#e74c3c" : "#7ba05b"}
                    strokeWidth={1.75}
                    dot={false}
                    isAnimationActive={false}
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>

          {/* Chart 2: Live FFT / PSD Spectrum */}
          <div
            className={`bg-[#2c3e50] p-3 sm:p-4 rounded-xl border border-[#415b76] flex flex-col justify-between min-w-0 ${
              activeMobileChart === "fft" ? "block" : "hidden md:flex"
            }`}
          >
            <div className="flex items-center justify-between pb-2 border-b border-[#415b76]/60 gap-2 min-w-0">
              <div className="flex items-center gap-2 min-w-0 truncate">
                <Sliders className="w-4 h-4 text-[#7ba05b] shrink-0" />
                <h2 className="text-xs sm:text-sm font-bold uppercase tracking-wider text-[#ecf0f1] truncate">
                  FFT Spectrum (0–30 Hz)
                </h2>
              </div>
              <div className="flex items-center gap-1.5 text-[10px] sm:text-xs font-mono shrink-0">
                <span className="inline-block w-2.5 h-2.5 rounded bg-[#7ba05b]" />
                <span className="text-[#ecf0f1]">8–12Hz Alpha</span>
              </div>
            </div>

            <div className="h-[240px] md:h-[280px] w-full bg-[#1a252f] rounded-lg p-1.5 mt-2.5 border border-[#415b76]/40 min-w-0">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={fftChartData}
                  margin={{ top: 8, right: 8, left: -18, bottom: 0 }}
                >
                  <XAxis
                    dataKey="freq"
                    tick={{ fill: "#bdc3c7", fontSize: 10 }}
                    stroke="#415b76"
                    minTickGap={28}
                  />
                  <YAxis tick={{ fill: "#bdc3c7", fontSize: 10 }} stroke="#415b76" />
                  <Tooltip
                    contentStyle={{ backgroundColor: "#2c3e50", borderColor: "#415b76", fontSize: 11 }}
                    labelStyle={{ color: "#bdc3c7" }}
                  />
                  <Bar dataKey="psd" isAnimationActive={false}>
                    {fftChartData.map((entry, index) => (
                      <Cell
                        key={`cell-${index}`}
                        fill={entry.isAlpha ? "#7ba05b" : "#3d536b"}
                        stroke={entry.isAlpha ? "#8bc34a" : "#415b76"}
                        strokeWidth={1}
                      />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>
      </section>

      {/* 3. ARF Gauge & 2.0s Hysteresis Progress Bar */}
      <section className="bg-[#2c3e50] p-3 sm:p-4 rounded-xl border border-[#415b76] space-y-3 min-w-0">
        <div className="flex items-center justify-between border-b border-[#415b76]/60 pb-2 min-w-0">
          <div className="flex items-center gap-2 min-w-0">
            <Gauge className="w-4 h-4 text-[#7ba05b] shrink-0" />
            <h2 className="text-xs sm:text-sm font-bold uppercase tracking-wider text-[#ecf0f1] truncate">
              Alpha Rhythm Factor (ARF)
            </h2>
          </div>
          <span
            className={`text-xs px-2.5 py-0.5 rounded font-mono font-bold shrink-0 ${
              telemetry.state === "RELAX"
                ? "bg-[#2d5a4a] text-[#7ba05b] border border-[#7ba05b]"
                : "bg-[#34495e] text-[#bdc3c7] border border-[#415b76]"
            }`}
          >
            {telemetry.state}
          </span>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 min-w-0">
          {/* Readout & Threshold Bar */}
          <div className="space-y-1.5 min-w-0">
            <div className="flex items-baseline justify-between text-xs font-mono">
              <div>
                <span className="text-2xl sm:text-3xl font-extrabold font-mono text-[#ecf0f1]">
                  {telemetry.arf.toFixed(3)}
                </span>
                <span className="text-[11px] text-[#bdc3c7] ml-2">ARF Ratio</span>
              </div>
              <div className="text-right">
                <span className="text-[10px] text-[#bdc3c7] block">Threshold (θ)</span>
                <span className="text-xs font-mono font-bold text-[#f39c12]">
                  {telemetry.threshold.toFixed(3)}
                </span>
              </div>
            </div>

            <div className="w-full bg-[#1a252f] h-3 rounded-full overflow-hidden border border-[#415b76]">
              <div
                className={`h-full transition-all duration-150 ${
                  isAlphaActive ? "bg-[#7ba05b]" : "bg-[#415b76]"
                }`}
                style={{ width: `${Math.min(100, (telemetry.arf / 1.0) * 100)}%` }}
              />
            </div>
            <div className="flex justify-between text-[10px] text-[#bdc3c7] font-mono">
              <span>0.0 (Noise)</span>
              <span className="text-[#f39c12]">θ ({telemetry.threshold.toFixed(2)})</span>
              <span>1.0 (Alpha)</span>
            </div>
          </div>

          {/* 2.0s Continuous Hold Timer Progress */}
          <div className="p-2.5 sm:p-3 rounded-lg bg-[#34495e]/60 border border-[#415b76]/50 flex flex-col justify-between space-y-1.5 min-w-0">
            <div className="flex justify-between items-center text-xs font-mono">
              <span className="text-[#bdc3c7]">2.0s Continuous Hold:</span>
              <span className="font-bold text-[#7ba05b]">
                {telemetry.hold_sec.toFixed(2)}s / 2.00s
              </span>
            </div>
            <div className="w-full bg-[#1a252f] h-2.5 rounded-full overflow-hidden border border-[#415b76]">
              <div
                className={`h-full transition-all duration-150 ${
                  holdProgress >= 100 ? "bg-[#8bc34a] animate-pulse" : "bg-[#7ba05b]"
                }`}
                style={{ width: `${holdProgress}%` }}
              />
            </div>
            <div className="text-[10px] text-[#bdc3c7] font-mono text-right">
              {holdProgress >= 100 ? "Triggered (Command Dispatched)" : `${holdProgress.toFixed(0)}% to trigger`}
            </div>
          </div>
        </div>
      </section>

      {/* 4. Directional Scanning Menu Cards */}
      <section className="bg-[#2c3e50] p-3 sm:p-4 rounded-xl border border-[#415b76] space-y-2.5 min-w-0">
        <div className="flex items-center justify-between border-b border-[#415b76]/60 pb-2 min-w-0">
          <h2 className="text-xs sm:text-sm font-bold uppercase tracking-wider text-[#ecf0f1]">
            3-Second Directional Scanning Menu
          </h2>
          <div className="text-[11px] sm:text-xs font-mono text-[#bdc3c7]">
            State:{" "}
            <span className="text-[#7ba05b] font-bold">
              {telemetry.menu_locked ? `LOCKED: ${telemetry.menu_locked}` : `HIGHLIGHT: ${telemetry.menu_highlighted}`}
            </span>
          </div>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 sm:gap-3 min-w-0">
          {[
            { name: "FORWARD", code: "0x01", icon: ArrowUp },
            { name: "LEFT", code: "0x02", icon: ArrowLeft },
            { name: "RIGHT", code: "0x03", icon: ArrowRight },
            { name: "STOP", code: "0x00", icon: Square },
          ].map((item) => {
            const isHighlighted = telemetry.menu_highlighted === item.name;
            const isLocked = telemetry.menu_locked === item.name;
            const Icon = item.icon;

            let cardStyle = "bg-[#34495e] border-[#415b76]/60 text-[#bdc3c7]";
            if (isLocked) {
              cardStyle = "bg-[#2d5a4a] border-[#7ba05b] text-white shadow-lg shadow-[#2d5a4a]/50 ring-2 ring-[#8bc34a]";
            } else if (isHighlighted) {
              cardStyle = "bg-[#3d536b] border-[#7ba05b] text-[#ecf0f1] ring-2 ring-[#7ba05b]/60 animate-pulse";
            }

            return (
              <div
                key={item.name}
                className={`p-3 rounded-xl border flex flex-col items-center justify-center text-center transition-all min-w-0 ${cardStyle}`}
              >
                <Icon className="w-5 h-5 mb-1 shrink-0" />
                <div className="text-xs sm:text-sm font-bold font-mono tracking-wider truncate w-full">
                  {item.name}
                </div>
                <div className="text-[10px] font-mono opacity-80">{item.code}</div>
                {isLocked && (
                  <span className="mt-1.5 text-[9px] px-1.5 py-0.5 rounded bg-[#8bc34a] text-black font-bold uppercase shrink-0">
                    DISPATCHED
                  </span>
                )}
                {isHighlighted && !isLocked && (
                  <span className="mt-1.5 text-[9px] px-1.5 py-0.5 rounded bg-[#7ba05b]/30 text-[#7ba05b] font-mono uppercase shrink-0">
                    SCANNING
                  </span>
                )}
              </div>
            );
          })}
        </div>
      </section>

      {/* 5. Collapsible TX/RX Packet Inspector */}
      <section className="bg-[#2c3e50] p-3 sm:p-4 rounded-xl border border-[#415b76] space-y-2 min-w-0">
        <button
          onClick={() => setIsPacketLogOpen(!isPacketLogOpen)}
          className="w-full flex items-center justify-between text-left border-b border-[#415b76]/60 pb-2 min-w-0"
        >
          <div className="flex items-center gap-2 min-w-0">
            <Terminal className="w-4 h-4 text-[#7ba05b] shrink-0" />
            <h2 className="text-xs sm:text-sm font-bold uppercase tracking-wider text-[#ecf0f1] truncate">
              Live TX / RX Packet Inspector
            </h2>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            <span className="text-[10px] sm:text-xs font-mono text-[#bdc3c7]">
              {telemetry.packet_log.length} packets
            </span>
            {isPacketLogOpen ? (
              <ChevronUp className="w-4 h-4 text-[#bdc3c7]" />
            ) : (
              <ChevronDown className="w-4 h-4 text-[#bdc3c7]" />
            )}
          </div>
        </button>

        {isPacketLogOpen && (
          <div className="max-h-36 sm:max-h-56 w-full bg-[#161f27] rounded-lg p-2.5 overflow-y-auto overflow-x-auto font-mono text-[11px] sm:text-xs text-[#bdc3c7] space-y-1 border border-[#415b76]/40 break-all min-w-0">
            {telemetry.packet_log.length === 0 ? (
              <div className="text-[#7f8c8d]">No packets logged yet...</div>
            ) : (
              telemetry.packet_log.map((entry, idx) => {
                const isTX = entry.includes("TX ->");
                const isRX = entry.includes("RX <-");
                const isBlocked = entry.includes("409") || entry.includes("BLOCKED");

                let color = "text-[#ecf0f1]";
                if (isBlocked) color = "text-[#e74c3c] font-bold";
                else if (isTX) color = "text-[#7ba05b]";
                else if (isRX) color = "text-[#bdc3c7]";

                return (
                  <div key={idx} className={`${color} leading-relaxed`}>
                    {entry}
                  </div>
                );
              })
            )}
            <div ref={terminalBottomRef} />
          </div>
        )}
      </section>
    </main>
  );
}
