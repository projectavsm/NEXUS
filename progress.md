# Project Progress

## 1. Project Architecture & Development Environment

- **Structured modular package:** Established a clean separation of concerns across `core/`, `hardware/`, `network/`, and `tests/` so hardware drivers and mathematical engines can be maintained independently.
- **Virtual environment (`venv`):** Isolated Python dependencies (`numpy`, `scipy`, `requests`, and `pytest`) to match the execution runtime when deploying to the Raspberry Pi 5.

## 2. Synthetic EEG Signal Engine (`core/signal_generator.py`)

- **Sampling simulation:** Generates real-time digital streaming data at $250\text{ Hz}$, matching the native ADS1115 ADC sampling frequency.
- **State simulation:** Mocks raw scalp potentials with Gaussian noise ($\text{ARF} \approx 0.01\text{--}0.03$) to represent an eyes-open/focused state, and injects a high-amplitude $10\text{ Hz}$ sine wave ($\text{ARF} \approx 0.40\text{--}0.96$) to simulate eyes-closed alpha-band activation.

## 3. Digital Signal Processing Pipeline (`core/dsp_engine.py`)

- **Windowing and spectral analysis:** Computes Fast Fourier Transforms (FFT) over a 256-sample window with a Hanning window function to eliminate spectral leakage.
- **Power spectral density (PSD):** Calculates power distribution across the frequency spectrum.
- **Alpha Recognition Factor (ARF):** Extracts power specifically within the $8\text{--}12\text{ Hz}$ band relative to total spectral power to derive a normalized decision metric.

## 4. Hysteresis State Machine (`core/state_machine.py`)

- **Accidental trigger protection:** Prevents brief blinks, eye flinches, or transient noise spikes from falsely triggering wheelchair movement.
- **Time-threshold gate:** Measures continuous elapsed time when $\text{ARF} \ge 0.35$. At exactly $2.0\text{ seconds}$, it emits a single boolean pulse (`Triggered: True`) and resets automatically when the user's eyes reopen.

## 5. Network Communication Module (`network/esp32_client.py`)

- **HTTP wireless dispatcher:** Formats and dispatches standard JSON/POST payloads (`{"command": "FORWARD", "code": 1}`) to the target ESP32 IP endpoint (`192.168.4.1`).
- **Fault-tolerant fallback:** Uses exception handling to log events gracefully in offline mode without crashing the processing loop when the physical ESP32 is disconnected.

## 6. Hardware Abstraction & Calibration (`hardware/ads1115_reader.py`, `main.py`)

- **`EEGSource` interface:** Implemented `SimulatedEEGSource` for Windows `--sim` continuous execution and `ADS1115EEGSource` for physical Raspberry Pi 5 I2C acquisition (`0x48`, 250 SPS) with lazy-loaded drivers and a 256-sample ring buffer with 50% overlap.
- **3-second baseline calibration:** Gathers 3 seconds of eyes-closed frames at startup to compute mean baseline alpha power and dynamically calibrate the threshold ($\theta = 0.7 \times \text{baseline}$).

## 7. Directional Scanning Menu (`core/menu_controller.py`)

- **Timed cyclic menu:** Implemented a 3.0-second auto-advancing directional menu cycling through `FORWARD (0x01)`, `LEFT (0x02)`, `RIGHT (0x03)`, and `STOP (0x00)`.
- **Lock & release control:** Locks and dispatches the highlighted command upon a 2.0-second continuous `RELAX` hold, automatically returning to `FOCUS` (`0x00` STOP) and resuming `IDLE` scanning upon eyes reopening.

## 8. Artifact Rejection & Automated Testing (`core/dsp_engine.py`, `tests/test_dsp.py`)

- **Tuned artifact rejection:** Implemented amplitude thresholding ($4.0\sigma$) to filter out blinks and EMG spikes without causing false rejections on clean Gaussian noise frames.
- **Automated test suite:** Verified complete pipeline functionality across DSP spectral analysis, hysteresis timing, menu transitions, and hardware fallback via 13 passing `pytest` unit tests.

## 9. ESP32 Motor & Safety Firmware (`firmware/esp32_motor.ino`)

- **Asynchronous REST server:** Configured `ESPAsyncWebServer` on port 80 to parse JSON command payloads (`POST /command`) from the Raspberry Pi 5.
- **Motor actuation:** Drives differential wheelchair motors via L298N/TB6612FNG H-bridge at a smooth 60% PWM duty cycle (`153/255`).
- **Dual-layer hardware safety:** Implemented a 1.0-second communication watchdog auto-stop alongside an HC-SR04 ultrasonic obstacle brake that cuts forward drive within $<20\text{ cm}$.

## 10. Real-Time Telemetry Server & Next.js Dashboard (`network/telemetry_server.py`, `dashboard/`)

- **FastAPI telemetry server:** Background daemon thread streaming real-time JSON frames via WebSockets (`0.0.0.0:8000/ws`) and exposing `/api/calibrate` and `/api/estop` endpoints.
- **Mobile-first static dashboard:** Built and statically exported a Next.js 14 workbench (`dashboard/out/`) served directly by Python, featuring live EEG waveforms, 0–30 Hz FFT (highlighted 8–12 Hz alpha band), ARF gauge, 4-way scanning cards, and a collapsible TX/RX packet inspector.

## 11. Version Control & Next Steps

- **Repository state:** Cleaned untracked dependencies with `.gitignore`, structured commit history, and verified end-to-end PC simulation.
- **Hardware deployment roadmap:** Flash `firmware/esp32_motor.ino` using Arduino IDE 2.x, validate 6-stage analog front-end (AFE) filtering, and deploy runtime to the Raspberry Pi 5.
