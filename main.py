import time
from core.signal_generator import EEGGenerator
from core.dsp_engine import DSPEngine
from core.state_machine import EEGStateMachine
from core.menu_controller import MenuController
from network.esp32_client import ESP32Client

def main():
    sample_rate = 250
    generator = EEGGenerator(sample_rate=sample_rate)
    dsp = DSPEngine(sample_rate=sample_rate, fft_size=256)
    state_machine = EEGStateMachine(arf_threshold=0.35, hold_duration_sec=2.0)
    menu = MenuController(scan_interval_sec=3.0)
    esp_client = ESP32Client(esp32_ip="192.168.4.1")

    print("\n--- NEXUS Core System Loop Simulation ---")
    print("Simulating stream: 3s Eyes Open -> 3s Eyes Closed -> 2s Eyes Open\n")

    # Timeline setup: 8 seconds total simulation at 0.2s steps
    simulation_steps = [
        (3.0, False, "Eyes Open (Focused)"),
        (3.0, True,  "Eyes Closed (Relaxed - Alpha Active)"),
        (2.0, False, "Eyes Open (Focused)")
    ]

    start_sim_time = time.time()

    for duration, alpha_active, label in simulation_steps:
        step_end = time.time() + duration
        print(f"\n>>> Phase Shift: {label} <<<")

        while time.time() < step_end:
            now = time.time()

            # 1. Fetch synthetic frame (0.2 seconds worth of data @ 250Hz)
            frame = generator.generate_frame(duration_sec=0.2, alpha_active=alpha_active)

            # 2. Safety 3-sigma artifact check
            if dsp.is_artifact(frame):
                print(f"[{menu.highlighted_command}] | ARF:  N/A  | State: ARTIFACT | Sent Command: None")
                time.sleep(0.2)
                continue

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

            # Concise terminal output: [Highlighted] | ARF | State | Sent Command
            print(f"[{menu.highlighted_command}] | ARF: {arf:.3f} | State: {menu.state} ({state_machine.state}) | Sent Command: {sent_str}")

            time.sleep(0.2)  # Tick rate

if __name__ == "__main__":
    main()
