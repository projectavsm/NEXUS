# NEXUS — Real-Time Alpha-Wave BCI for Mobile Automation

**NEXUS** is a low-cost, non-invasive, completely offline Brain-Computer Interface (BCI) built for individuals with severe motor paralysis. It extracts the physiological **alpha rhythm (8–12 Hz)**—which surges on voluntary eye closure and suppresses on eye opening—and translates it into real-time wireless wheelchair/motor commands with a layered hardware safety architecture.

## System Architecture

1. **Signal Acquisition & 6-Stage Analog Front-End (AFE)**
   - **Electrodes:** 3× Gold-cup Ag/AgCl scalp electrodes (`FP2+`, `O2-`, `A1` reference/ground) with conductive gel (`< 5 kΩ`).
   - **Conditioning Chain:** AD620AN Instrumentation Amplifier (`G ≈ 91`, 100 dB CMRR) → 50 Hz Twin-T Notch Filter (TL084CN) → 2nd-order High-Pass Filter (`fc = 7.2 Hz`) → 2nd-order Low-Pass Filter (`fc = 24 Hz`) → Variable-Gain AD620AN (`G = 91–500`) → Second 50 Hz Notch Filter.
2. **Edge Digital Processing (Raspberry Pi 5 / PC Simulation)**
   - **Digitization:** ADS1115 16-bit ADC over I2C (`0x48`) at `250 samples/sec` into a 256-sample circular ring buffer (50% overlap).
   - **DSP Pipeline:** Amplitude artifact rejection → Hanning window → 256-point rFFT (`0.977 Hz/bin`) → PSD → Alpha Band Power (`8–12 Hz`) → Alpha Recognition Factor (`ARF`).
   - **Calibration & Hysteresis:** 3-second eyes-closed startup calibration sets a per-user threshold ($\theta = 0.7 \times \text{baseline}$). A `2.0-second` continuous hold prevents accidental triggers from blinks.
3. **Directional Scanning Menu & Wireless Actuation (ESP32)**
   - Cycles through `FORWARD (0x01)` → `LEFT (0x02)` → `RIGHT (0x03)` → `STOP (0x00)` every `3.0 seconds`.
   - Holding eyes closed (`RELAX`) for `2.0s` locks and dispatches `HTTP POST` JSON (`{"command": "FORWARD", "code": 1}`) to the ESP32 (`192.168.4.1/command`). Opening eyes (`FOCUS`) immediately sends `STOP (0x00)`.
   - **Dual ESP32 Safety Layers:** 1-second communication watchdog (auto-stop on Wi-Fi dropout) + HC-SR04 ultrasonic emergency brake (`< 20 cm` obstacle override).
4. **Live Telemetry & Monitoring Dashboard**
   - Background **FastAPI + WebSocket** server (`0.0.0.0:8000`) streaming real-time EEG waveforms, 0–30 Hz FFT spectra, ARF/hysteresis state, and TX/RX packet logs to a mobile-responsive **Next.js 14** dashboard.

---

## Repository Structure

```text
NEXUS/
├── core/
│   ├── signal_generator.py   # 250 Hz synthetic EEG generator (Gaussian noise + 10 Hz alpha)
│   ├── dsp_engine.py         # Hanning window, rFFT, PSD, ARF, and artifact rejection
│   ├── state_machine.py      # 2.0-second hysteresis trigger gate
│   └── menu_controller.py    # 3.0-second directional scanning menu (FORWARD/LEFT/RIGHT/STOP)
├── hardware/
│   └── ads1115_reader.py     # Unified EEGSource (SimulatedEEGSource & Pi 5 ADS1115EEGSource)
├── network/
│   ├── esp32_client.py       # HTTP POST dispatcher with offline fallback logging
│   └── telemetry_server.py   # FastAPI WebSocket broadcaster + /api/calibrate & /api/estop
├── firmware/
│   └── esp32_motor.ino       # ESPAsyncWebServer, 60% PWM motor driver, 1s watchdog, HC-SR04 brake
├── dashboard/                # Next.js 14 + Tailwind CSS + Recharts monitoring UI (static export)
├── tests/
│   └── test_dsp.py           # pytest suite for DSP, artifact rejection, hysteresis & menu
├── main.py                   # Entry point (--sim / --live)
├── progress.md               # Detailed development log
└── README.md
```

---

## Prerequisites

- **Python 3.11+** (with `venv`)
- **Node.js 18+ & pnpm** (for dashboard development/rebuilding; not required on Raspberry Pi 5)
- **Arduino IDE 2.x** with `esp32` board package and libraries: `ESPAsyncWebServer`, `AsyncTCP`, `ArduinoJson`, `NewPing`

---

## Running Locally (Windows PC Simulation)

### 1. Clone & Set Up Python Environment

```powershell
git clone https://github.com/projectavsm/NEXUS.git
cd NEXUS

python -m venv venv
.\venv\Scripts\Activate.ps1
pip install numpy scipy requests pytest fastapi "uvicorn[standard]"
```

### 2. Run Automated Unit Tests

```powershell
pytest -v
```

### 3. Run Simulation + Dashboard (Single-Terminal / Pi 5 Mode)

If `dashboard/out/` is already built, FastAPI serves the Next.js UI directly on port `8000`:

```powershell
python main.py --sim
```

Open [http://localhost:8000](http://localhost:8000) in your browser.

*(To view on a phone on the same Wi-Fi network, run `ipconfig`, find your IPv4 address, and open `http://<your-ip>:8000`.)*

### 4. Run Dashboard in Dev Mode (Hot Reload)

If you are actively editing the Next.js UI, run the backend and frontend in two separate terminals:

**Terminal 1 (Python Backend):**
```powershell
.\venv\Scripts\Activate.ps1
python main.py --sim
```

**Terminal 2 (Next.js Frontend):**
```powershell
cd dashboard
pnpm install
pnpm dev
```

Open [http://localhost:3000](http://localhost:3000) in your browser. To rebuild the static export for the Raspberry Pi 5:

```powershell
pnpm build
```

---

## Deploying to Raspberry Pi 5 & ESP32

### Raspberry Pi 5 (Live Hardware Mode)

1. Enable I2C via `sudo raspi-config` → **Interface Options** → **I2C**.
2. Pull the repository and install Pi hardware dependencies inside `venv`:

```bash
git pull origin main
source venv/bin/activate
pip install adafruit-circuitpython-ads1x15
```

3. Launch in live ADC mode:

```bash
python main.py --live
```

Access the monitoring dashboard from any device on the Pi's hotspot at `http://<pi-ip>:8000`.

### ESP32 Firmware

1. Open `firmware/esp32_motor.ino` in Arduino IDE 2.x.
2. Update the `WIFI_SSID` and `WIFI_PASSWORD` constants to match your Raspberry Pi 5 hotspot.
3. Select **ESP32 Dev Module** and flash.

> [!NOTE]
> **Wiring Note:** Use a 1 kΩ / 2 kΩ voltage divider on the HC-SR04 ECHO pin (5V → 3.3V) to protect the ESP32 GPIO.

---

## Current Status & Roadmap

- [x] Synthetic 250 Hz EEG generator & 9-stage DSP/ARF pipeline
- [x] Amplitude artifact rejection & pytest unit test suite
- [x] 3-second calibration, 2-second hysteresis gate & 3-second directional menu
- [x] Unified EEGSource abstraction (`--sim` / `--live` ADS1115)
- [x] FastAPI WebSocket telemetry server & mobile-responsive Next.js dashboard
- [x] ESP32 motor controller firmware (1s watchdog + HC-SR04 emergency brake)
- [ ] Flash & bench-test ESP32 firmware with L298N/TB6612FNG + HC-SR04
- [ ] Breadboard & validate 6-stage Analog Front-End (AD620AN + TL084CN)
- [ ] Full hardware integration & multi-subject testing on Raspberry Pi 5
