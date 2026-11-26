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

- **HTTP wireless dispatcher:** Formats and dispatches standard JSON/POST payloads (`{"action": "FORWARD"}`) to the target ESP32 IP endpoint (`192.168.4.1`).
- **Fault-tolerant fallback:** Uses exception handling to log events gracefully in offline mode without crashing the processing loop when the physical ESP32 is disconnected.N