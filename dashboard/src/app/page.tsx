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

  // Auto-scroll packet terminal to bottom
  useEffect(() => {
    terminalBottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [telemetry.packet_log]);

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
      setEStopMessage("EMERGENCY STOP EXECUTED");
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
    <main className="min-h-screen bg-[#1a252f] text-[#ecf0f1] p-4 lg:p-6 space-y-5">
      {/* Top Header */}
      <header className="flex flex-col sm:flex-row items-start sm:items-center justify-between pb-3 border-b border-[#34495e] gap-3">
        <div className="flex items-center gap-3">
          <div className="p-2 rounded bg-[#2c3e50] border border-[#415b76]">
            <Activity className="w-6 h-6 text-[#7ba05b]" />
          </div>
          <div>
            <h1 className="text-xl font-bold tracking-wider uppercase text-[#ecf0f1] flex items-center gap-2">
              NEXUS BCI Telemetry Workbench
              <span className="text-xs px-2 py-0.5 rounded font-mono font-normal bg-[#2c3e50] text-[#bdc3c7] border border-[#415b76]">
                v2.0 Pi5 Ready
              </span>
            </h1>
            <p className="text-xs text-[#bdc3c7]">
              Real-time EEG Signal Processing & Autonomous Wheelchair Controller
            </p>
          </div>
        </div>

        {/* Live WS Status Pill */}
        <div className="flex items-center gap-2">
          {connected ? (
            <div className="flex items-center gap-2 px-3 py-1.5 rounded-full bg-[#2d5a4a]/40 border border-[#7ba05b] text-[#7ba05b] text-xs font-mono font-medium">
              <span className="w-2 h-2 rounded-full bg-[#7ba05b] animate-ping" />
              LIVE TELEMETRY WS (8000)
            </div>
          ) : (
            <div className="flex items-center gap-2 px-3 py-1.5 rounded-full bg-[#3b1e22] border border-[#e74c3c] text-[#e74c3c] text-xs font-mono font-medium">
              <span className="w-2 h-2 rounded-full bg-[#e74c3c]" />
              DISCONNECTED (RECONNECTING...)
            </div>
          )}
        </div>
      </header>

      {/* Emergency Alert Banner if triggered */}
      {telemetry.esp32.emergency_brake && (
        <div className="bg-[#e74c3c] text-white p-3 rounded-lg flex items-center justify-between font-bold animate-pulse shadow-lg">
          <div className="flex items-center gap-3">
            <AlertTriangle className="w-6 h-6" />
            <span>EMERGENCY BRAKE TRIGGERED: Ultrasonic obstacle detected (&lt;20 cm)! FORWARD commands blocked.</span>
          </div>
          <button
            onClick={triggerEStop}
            className="bg-black/30 hover:bg-black/50 text-white text-xs uppercase px-3 py-1 rounded"
          >
            Acknowledge & Stop
          </button>
        </div>
      )}

      {/* SECTION 1: System & Connection Health Bar */}
      <section className="grid grid-cols-1 md:grid-cols-4 gap-3 bg-[#2c3e50] p-4 rounded-xl border border-[#415b76] shadow-sm">
        {/* Source Mode */}
        <div className="flex items-center gap-3 p-2.5 rounded-lg bg-[#34495e] border border-[#415b76]/50">
          <Radio className="w-5 h-5 text-[#7ba05b]" />
          <div>
            <div className="text-[10px] text-[#bdc3c7] uppercase font-mono tracking-wider">Source Mode</div>
            <div className="text-sm font-semibold text-[#ecf0f1] font-mono">
              {telemetry.mode}
            </div>
            <div className="text-[11px] text-[#bdc3c7]">
              Sampling Rate: <span className="text-[#ecf0f1] font-mono">{telemetry.sample_rate} Hz</span>
            </div>
          </div>
        </div>

        {/* ESP32 Link Status */}
        <div className="flex items-center gap-3 p-2.5 rounded-lg bg-[#34495e] border border-[#415b76]/50">
          {telemetry.esp32.online ? (
            <Wifi className="w-5 h-5 text-[#7ba05b]" />
          ) : (
            <WifiOff className="w-5 h-5 text-[#e74c3c]" />
          )}
          <div>
            <div className="text-[10px] text-[#bdc3c7] uppercase font-mono tracking-wider">ESP32 Hardware Link</div>
            <div className="flex items-center gap-2">
              <span
                className={`text-xs px-2 py-0.5 rounded font-bold font-mono ${
                  telemetry.esp32.online
                    ? "bg-[#2d5a4a] text-[#7ba05b] border border-[#7ba05b]/40"
                    : "bg-[#3b1e22] text-[#e74c3c] border border-[#e74c3c]/40"
                }`}
              >
                {telemetry.esp32.online ? "ONLINE" : "OFFLINE / MOCK"}
              </span>
              <span className="text-xs font-mono text-[#bdc3c7]">{telemetry.esp32.ip}</span>
            </div>
            <div className="text-[11px] text-[#bdc3c7] font-mono">
              Latency: {telemetry.esp32.latency_ms > 0 ? `${telemetry.esp32.latency_ms} ms` : "0 ms"}
            </div>
          </div>
        </div>

        {/* Watchdog Status */}
        <div className="flex items-center gap-3 p-2.5 rounded-lg bg-[#34495e] border border-[#415b76]/50">
          <ShieldCheck className="w-5 h-5 text-[#7ba05b]" />
          <div>
            <div className="text-[10px] text-[#bdc3c7] uppercase font-mono tracking-wider">Safety Layer 1</div>
            <div className="text-sm font-semibold text-[#ecf0f1] flex items-center gap-1.5">
              1.0s Watchdog
              <span className="text-xs px-1.5 py-0.2 rounded bg-[#2d5a4a] text-[#7ba05b] font-mono">ACTIVE</span>
            </div>
            <div className="text-[11px] text-[#bdc3c7]">Auto-brake on packet timeout</div>
          </div>
        </div>

        {/* Ultrasonic Sensor Status */}
        <div className="flex items-center gap-3 p-2.5 rounded-lg bg-[#34495e] border border-[#415b76]/50">
          {telemetry.esp32.emergency_brake ? (
            <ShieldAlert className="w-5 h-5 text-[#e74c3c] animate-bounce" />
          ) : (
            <ShieldCheck className="w-5 h-5 text-[#7ba05b]" />
          )}
          <div>
            <div className="text-[10px] text-[#bdc3c7] uppercase font-mono tracking-wider">Safety Layer 2</div>
            <div className="text-sm font-semibold text-[#ecf0f1]">
              HC-SR04 Brake:{" "}
              {telemetry.esp32.dist_cm !== null ? (
                <span className="font-mono">{telemetry.esp32.dist_cm} cm</span>
              ) : (
                <span className="text-[#7ba05b] font-mono">Clear</span>
              )}
            </div>
            <div className="text-[11px] text-[#bdc3c7]">
              {telemetry.esp32.emergency_brake ? (
                <span className="text-[#e74c3c] font-bold">BRAKE ACTIVE (&lt;20cm)</span>
              ) : (
                "Hard threshold at 20 cm"
              )}
            </div>
          </div>
        </div>
      </section>

      {/* SECTION 2: Real-Time Signal & Frequency Telemetry */}
      <section className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        {/* Time-Domain Waveform */}
        <div className="lg:col-span-2 bg-[#2c3e50] p-4 rounded-xl border border-[#415b76] flex flex-col space-y-3">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Activity className="w-4 h-4 text-[#7ba05b]" />
              <h2 className="text-sm font-bold uppercase tracking-wider text-[#ecf0f1]">
                Time-Domain EEG Waveform (256-Sample Frame)
              </h2>
            </div>
            {telemetry.artifact_rejected && (
              <span className="flex items-center gap-1.5 px-2 py-0.5 rounded bg-[#e74c3c] text-white text-xs font-bold animate-pulse-fast">
                <AlertTriangle className="w-3.5 h-3.5" />
                ARTIFACT REJECTED (&gt;3σ)
              </span>
            )}
          </div>
          <div className="h-44 w-full bg-[#1a252f] rounded-lg p-2 border border-[#415b76]/40">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={waveformChartData}>
                <XAxis dataKey="sample" hide />
                <YAxis domain={[-15, 15]} tick={{ fill: "#bdc3c7", fontSize: 10 }} stroke="#415b76" />
                <Tooltip
                  contentStyle={{ backgroundColor: "#2c3e50", borderColor: "#415b76", fontSize: 11 }}
                  labelStyle={{ color: "#bdc3c7" }}
                />
                <Line
                  type="monotone"
                  dataKey="voltage"
                  stroke={telemetry.artifact_rejected ? "#e74c3c" : "#7ba05b"}
                  strokeWidth={1.8}
                  dot={false}
                  isAnimationActive={false}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* ARF Meter & Hysteresis Hold Progress */}
        <div className="bg-[#2c3e50] p-4 rounded-xl border border-[#415b76] flex flex-col justify-between space-y-4">
          <div className="flex items-center justify-between border-b border-[#415b76]/60 pb-2">
            <div className="flex items-center gap-2">
              <Gauge className="w-4 h-4 text-[#7ba05b]" />
              <h2 className="text-sm font-bold uppercase tracking-wider text-[#ecf0f1]">
                Alpha Rhythm Factor (ARF)
              </h2>
            </div>
            <span
              className={`text-xs px-2 py-0.5 rounded font-mono font-bold ${
                telemetry.state === "RELAX"
                  ? "bg-[#2d5a4a] text-[#7ba05b] border border-[#7ba05b]"
                  : "bg-[#34495e] text-[#bdc3c7] border border-[#415b76]"
              }`}
            >
              {telemetry.state} (Eeg State)
            </span>
          </div>

          {/* ARF Value & Threshold Comparison */}
          <div className="space-y-2">
            <div className="flex items-baseline justify-between">
              <div>
                <span className="text-3xl font-extrabold font-mono text-[#ecf0f1]">
                  {telemetry.arf.toFixed(3)}
                </span>
                <span className="text-xs text-[#bdc3c7] ml-2">Normalized ARF</span>
              </div>
              <div className="text-right">
                <span className="text-xs text-[#bdc3c7] block">Threshold (θ)</span>
                <span className="text-sm font-mono font-bold text-[#f39c12]">
                  {telemetry.threshold.toFixed(3)}
                </span>
              </div>
            </div>

            {/* Threshold Progress Bar */}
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
              <span className="text-[#f39c12]">Threshold θ ({telemetry.threshold.toFixed(2)})</span>
              <span>1.0 (Pure Alpha)</span>
            </div>
          </div>

          {/* Hysteresis Hold Progress (2.0s Hold) */}
          <div className="p-3 rounded-lg bg-[#34495e]/60 border border-[#415b76]/50 space-y-1.5">
            <div className="flex justify-between text-xs font-mono">
              <span className="text-[#bdc3c7]">2.0s Continuous Hold Timer:</span>
              <span className="font-bold text-[#7ba05b]">{telemetry.hold_sec.toFixed(2)}s / 2.00s</span>
            </div>
            <div className="w-full bg-[#1a252f] h-2.5 rounded-full overflow-hidden border border-[#415b76]">
              <div
                className={`h-full transition-all duration-150 ${
                  holdProgress >= 100 ? "bg-[#8bc34a] animate-pulse" : "bg-[#7ba05b]"
                }`}
                style={{ width: `${holdProgress}%` }}
              />
            </div>
          </div>
        </div>
      </section>

      {/* SECTION 2 Continued: Live FFT / PSD Spectrum */}
      <section className="bg-[#2c3e50] p-4 rounded-xl border border-[#415b76] space-y-3">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Sliders className="w-4 h-4 text-[#7ba05b]" />
            <h2 className="text-sm font-bold uppercase tracking-wider text-[#ecf0f1]">
              Live FFT / Power Spectral Density (0–30 Hz)
            </h2>
          </div>
          <div className="flex items-center gap-2 text-xs font-mono">
            <span className="inline-block w-3 h-3 rounded bg-[#7ba05b]" />
            <span className="text-[#ecf0f1]">8–12 Hz Alpha Band</span>
            <span className="inline-block w-3 h-3 rounded bg-[#415b76] ml-3" />
            <span className="text-[#bdc3c7]">Other Spectrum</span>
          </div>
        </div>
        <div className="h-44 w-full bg-[#1a252f] rounded-lg p-2 border border-[#415b76]/40">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={fftChartData}>
              <XAxis dataKey="freq" tick={{ fill: "#bdc3c7", fontSize: 10 }} stroke="#415b76" />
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
      </section>

      {/* SECTION 3: Wheelchair / Motor Control Panel */}
      <section className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        {/* 4-Directional Scanning Menu */}
        <div className="lg:col-span-2 bg-[#2c3e50] p-4 rounded-xl border border-[#415b76] space-y-3">
          <div className="flex items-center justify-between border-b border-[#415b76]/60 pb-2">
            <h2 className="text-sm font-bold uppercase tracking-wider text-[#ecf0f1]">
              3-Second Directional Scanning Menu
            </h2>
            <div className="text-xs font-mono text-[#bdc3c7]">
              Active Selection:{" "}
              <span className="text-[#7ba05b] font-bold">
                {telemetry.menu_locked ? `LOCKED: ${telemetry.menu_locked}` : `HIGHLIGHT: ${telemetry.menu_highlighted}`}
              </span>
            </div>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            {[
              { name: "FORWARD", code: "0x01", icon: ArrowUp },
              { name: "LEFT", code: "0x02", icon: ArrowLeft },
              { name: "RIGHT", code: "0x03", icon: ArrowRight },
              { name: "STOP", code: "0x00", icon: Square },
            ].map((item) => {
              const isHighlighted = telemetry.menu_highlighted === item.name;
              const isLocked = telemetry.menu_locked === item.name;
              const Icon = item.icon;

              let cardStyle = "bg-[#34495e] border-[#415b76] text-[#bdc3c7]";
              if (isLocked) {
                cardStyle = "bg-[#2d5a4a] border-[#7ba05b] text-white shadow-lg shadow-[#2d5a4a]/50";
              } else if (isHighlighted) {
                cardStyle = "bg-[#3d536b] border-[#7ba05b] text-[#ecf0f1] ring-2 ring-[#7ba05b]/60 animate-pulse";
              }

              return (
                <div
                  key={item.name}
                  className={`p-3.5 rounded-xl border flex flex-col items-center justify-center text-center transition-all ${cardStyle}`}
                >
                  <Icon className="w-6 h-6 mb-1.5" />
                  <div className="text-sm font-bold font-mono tracking-wider">{item.name}</div>
                  <div className="text-[10px] font-mono opacity-80">{item.code}</div>
                  {isLocked && (
                    <span className="mt-2 text-[10px] px-1.5 py-0.5 rounded bg-[#8bc34a] text-black font-bold uppercase">
                      DISPATCHED
                    </span>
                  )}
                  {isHighlighted && !isLocked && (
                    <span className="mt-2 text-[10px] px-1.5 py-0.5 rounded bg-[#7ba05b]/30 text-[#7ba05b] font-mono uppercase">
                      SCANNING
                    </span>
                  )}
                </div>
              );
            })}
          </div>
        </div>

        {/* Quick Action Buttons */}
        <div className="bg-[#2c3e50] p-4 rounded-xl border border-[#415b76] flex flex-col justify-between space-y-3">
          <h2 className="text-sm font-bold uppercase tracking-wider text-[#ecf0f1] border-b border-[#415b76]/60 pb-2">
            Hardware & Safety Actions
          </h2>

          <div className="space-y-3">
            <button
              onClick={triggerCalibrate}
              disabled={isCalibrating}
              className={`w-full py-3 px-4 rounded-lg font-bold text-sm uppercase tracking-wider flex items-center justify-center gap-2 border transition ${
                isCalibrating
                  ? "bg-[#34495e] border-[#415b76] text-[#bdc3c7]"
                  : "bg-[#2d5a4a] hover:bg-[#356a57] border-[#7ba05b] text-white shadow-md"
              }`}
            >
              <RotateCcw className={`w-4 h-4 ${isCalibrating ? "animate-spin" : ""}`} />
              {isCalibrating ? "Calibrating (3s Eyes Closed)..." : "Calibrate Baseline (3s)"}
            </button>

            <button
              onClick={triggerEStop}
              className="w-full py-3 px-4 rounded-lg font-bold text-sm uppercase tracking-wider flex items-center justify-center gap-2 bg-[#e74c3c] hover:bg-[#c0392b] text-white shadow-lg border border-red-400 transition"
            >
              <Octagon className="w-5 h-5 fill-white text-[#e74c3c]" />
              EMERGENCY STOP (E-STOP)
            </button>

            {eStopMessage && (
              <div className="text-xs text-center font-mono text-[#e74c3c] font-bold animate-pulse">
                {eStopMessage}
              </div>
            )}
          </div>

          <div className="text-[11px] text-[#bdc3c7] font-mono">
            Direct REST dispatch to <span className="text-[#ecf0f1]">POST /api/estop</span> &amp;{" "}
            <span className="text-[#ecf0f1]">POST /api/calibrate</span>
          </div>
        </div>
      </section>

      {/* SECTION 4: Live TX / RX Packet Inspector */}
      <section className="bg-[#2c3e50] p-4 rounded-xl border border-[#415b76] space-y-2">
        <div className="flex items-center justify-between border-b border-[#415b76]/60 pb-2">
          <div className="flex items-center gap-2">
            <Terminal className="w-4 h-4 text-[#7ba05b]" />
            <h2 className="text-sm font-bold uppercase tracking-wider text-[#ecf0f1]">
              Live TX / RX Packet Inspector
            </h2>
          </div>
          <span className="text-xs font-mono text-[#bdc3c7]">
            {telemetry.packet_log.length} logged packets
          </span>
        </div>

        <div className="h-36 w-full bg-[#161f27] rounded-lg p-3 overflow-y-auto font-mono text-xs text-[#bdc3c7] space-y-1 border border-[#415b76]/40">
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
      </section>
    </main>
  );
}
