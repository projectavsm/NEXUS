import time
import argparse
from core.dsp_engine import DSPEngine, calibrate_baseline
from core.state_machine import EEGStateMachine
from core.menu_controller import MenuController
from hardware.ads1115_reader import SimulatedEEGSource, ADS1115EEGSource
from network.esp32_client import ESP32Client
from network.telemetry_server import TelemetryServer

def main():
    parser = argparse.ArgumentParser(description="NEXUS BCI Wheelchair Controller")
    parser.add_argument("--sim", action="store_true", default=False, help="Use simulated EEG source (default)")
    parser.add_argument("--live", action="store_true", default=False, help="Use live ADS1115 hardware EEG source")
    parser.add_argument("--once", action="store_true", default=False, help="Run simulation loop once instead of continuously")
    parser.add_argument("--port", type=int, default=8000, help="Telemetry server port (default 8000)")
    args = parser.parse_args()

    sample_rate = 250
    is_live = args.live

    print("\n=============================================")
    print("   NEXUS BCI System Controller Initializing   ")
    print("=============================================")

    if is_live:
        print("[HARDWARE] Mode: LIVE (ADS1115 ADC @ 250 SPS, I2C 0x48)")
        source = ADS1115EEGSource(sample_rate=sample_rate)
    else:
        print("[SIMULATION] Mode: SIMULATED (Synthetic EEG Generator)")
        source = SimulatedEEGSource(sample_rate=sample_rate)

    dsp = DSPEngine(sample_rate=sample_rate, fft_size=256)
    state_machine = EEGStateMachine(arf_threshold=0.35, hold_duration_sec=2.0)
    menu = MenuController(scan_interval_sec=3.0)
    esp_client = ESP32Client(esp32_ip="192.168.4.1")

    # Initialize and start Telemetry Server
    telemetry = TelemetryServer(host="0.0.0.0", port=args.port)

    # Wire up REST control endpoints
    def handle_calibrate():
        print("\n[API] Calibration triggered via POST /api/calibrate (3s Eyes Closed)...")
        c = calibrate_baseline(source, dsp, duration_sec=3.0, state_machine=state_machine)
        print(f"[API] Calibration complete: Baseline = {c.baseline:.3f} | New Threshold = {state_machine.arf_threshold:.3f}")
        return {"baseline": c.baseline, "threshold": state_machine.arf_threshold}

    def handle_estop():
        print("\n[API] EMERGENCY STOP triggered via POST /api/estop! Stopping motors and resetting menu.")
        menu.unlock()
        esp_client.send_command("STOP", 0x00)
        return {"status": "STOP dispatched", "menu_state": "IDLE"}

    telemetry.on_calibrate = handle_calibrate
    telemetry.on_estop = handle_estop
    telemetry.start()
    print(f"[TELEMETRY] Server running at http://0.0.0.0:{args.port} (WS /ws, REST /api/*)")

    # Run initial 3-second baseline calibration at startup
    print("\n[CALIBRATION] Starting initial 3-second baseline calibration (Eyes Closed)...")
    calib = calibrate_baseline(source, dsp, duration_sec=3.0, state_machine=state_machine)
    print(f"[CALIBRATION] Complete: Baseline ARF = {calib.baseline:.3f} | Threshold set to = {state_machine.arf_threshold:.3f}\n")

    print("--- NEXUS Core System Loop Simulation ---")
    loop_mode_str = "single cycle (--once)" if args.once else "continuous loop (Ctrl+C to stop)"
    print(f"Simulating stream in {loop_mode_str}: 3s Eyes Open -> 3s Eyes Closed -> 2s Eyes Open\n")

    # Timeline setup: 8 seconds per cycle at 0.2s steps
    simulation_steps = [
        (3.0, False, "Eyes Open (Focused)"),
        (3.0, True,  "Eyes Closed (Relaxed - Alpha Active)"),
        (2.0, False, "Eyes Open (Focused)")
    ]

    cycle_count = 0
    try:
        while True:
            cycle_count += 1
            if cycle_count > 1:
                print(f"\n--- Cycle #{cycle_count} ---")

            for duration, alpha_active, label in simulation_steps:
                step_end = time.time() + duration
                print(f"\n>>> Phase Shift: {label} <<<")

                if isinstance(source, SimulatedEEGSource):
                    source.alpha_active = alpha_active

                while time.time() < step_end:
                    now = time.time()

                    # 1. Fetch frame from EEG source (256 samples @ 250Hz)
                    frame = source.get_frame(num_samples=dsp.fft_size)

                    # 2. Safety amplitude artifact check
                    is_artifact = dsp.is_artifact(frame)

                    # 3. Compute PSD & ARF
                    freqs, psd = dsp.compute_psd(frame)
                    arf = dsp.calculate_arf(freqs, psd)

                    # 4. Update State Machine
                    triggered = state_machine.update(arf, current_time=now)
                    is_focus = (arf < state_machine.arf_threshold)

                    # 5. Update Menu Controller & Handle Command Dispatch
                    cmd_to_send = menu.update(current_time=now, triggered=triggered, is_focus=is_focus)

                    sent_str = "None"
                    if cmd_to_send:
                        cmd_name, cmd_code = cmd_to_send
                        sent_str = f"{cmd_name} (0x{cmd_code:02X})"
                        esp_client.send_command(cmd_name, cmd_code)

                    # Calculate hold seconds
                    hold_sec = round(now - state_machine.high_arf_start_time, 2) if state_machine.high_arf_start_time else 0.0

                    # 6. Build and broadcast live telemetry frame
                    freq_mask = (freqs >= 0) & (freqs <= 30)
                    telemetry_frame = {
                        "timestamp": now,
                        "mode": "LIVE ADS1115 0x48" if is_live else "SIMULATION",
                        "sample_rate": sample_rate,
                        "waveform": [round(float(v), 2) for v in frame[-128:]],
                        "artifact_rejected": bool(is_artifact),
                        "fft_freqs": [round(float(f), 1) for f in freqs[freq_mask]],
                        "fft_psd": [round(float(p), 3) for p in psd[freq_mask]],
                        "arf": round(float(arf), 3),
                        "threshold": round(float(state_machine.arf_threshold), 3),
                        "hold_sec": hold_sec,
                        "state": state_machine.state,
                        "menu_highlighted": menu.highlighted_command,
                        "menu_locked": menu.locked_item[0] if menu.state == "LOCKED" and menu.locked_item else None,
                        "esp32": esp_client.get_status(),
                        "packet_log": list(esp_client.packet_log),
                    }
                    telemetry.broadcast(telemetry_frame)

                    # Concise terminal output: [Highlighted] | ARF | State | Sent Command
                    if is_artifact:
                        print(f"[{menu.highlighted_command}] | ARF:  N/A  | State: ARTIFACT | Sent Command: None")
                    else:
                        print(f"[{menu.highlighted_command}] | ARF: {arf:.3f} | State: {menu.state} ({state_machine.state}) | Sent Command: {sent_str}")

                    time.sleep(0.2)  # Tick rate

            if args.once:
                break
    except KeyboardInterrupt:
        print("\n\n[SHUTDOWN] Interrupted by user (Ctrl+C). Stopping motors cleanly.")
        esp_client.send_command("STOP", 0x00)

if __name__ == "__main__":
    main()
