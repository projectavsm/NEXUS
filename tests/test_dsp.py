import numpy as np
import pytest
from core.dsp_engine import DSPEngine
from core.state_machine import EEGStateMachine
from core.menu_controller import MenuController

# ---------------------------------------------------------------------------
# Task 2.1: DSP Engine Tests
# ---------------------------------------------------------------------------

def test_dsp_alpha_sine_wave_high_arf():
    """10 Hz alpha sine wave yields high ARF (> 0.70)."""
    dsp = DSPEngine(sample_rate=250, fft_size=256)
    t = np.linspace(0, 1.0, 250, endpoint=False)
    # Pure 10 Hz Alpha Wave
    signal = 10.0 * np.sin(2 * np.pi * 10.0 * t)

    freqs, psd = dsp.compute_psd(signal)
    arf = dsp.calculate_arf(freqs, psd)

    assert arf > 0.70, f"Expected high ARF for 10Hz sine, got {arf:.3f}"

def test_dsp_gaussian_noise_low_arf():
    """Pure Gaussian noise yields low ARF (< 0.20), well below threshold (0.35)."""
    dsp = DSPEngine(sample_rate=250, fft_size=256)
    np.random.seed(42)
    noise = np.random.normal(0, 1.5, 250)

    freqs, psd = dsp.compute_psd(noise)
    arf = dsp.calculate_arf(freqs, psd)

    assert arf < 0.20, f"Expected low ARF for white noise, got {arf:.3f}"

def test_dsp_3sigma_spike_rejected():
    """3-sigma amplitude spike artifact is detected and rejected."""
    dsp = DSPEngine(sample_rate=250, fft_size=256)
    
    # 1. Normal sine wave is not an artifact
    t = np.linspace(0, 1.0, 250, endpoint=False)
    normal_signal = 5.0 * np.sin(2 * np.pi * 10.0 * t)
    assert not dsp.is_artifact(normal_signal), "Clean sine wave should not be flagged as artifact"

    # 2. Baseline signal with sharp transient spike (e.g. eye blink / electrode artifact)
    np.random.seed(123)
    spike_signal = np.random.normal(0, 1.0, 250)
    # Inject a large 20-sigma outlier spike
    spike_signal[100] = 30.0

    assert dsp.is_artifact(spike_signal), "Spike frame exceeding 3*std must be flagged as artifact"

# ---------------------------------------------------------------------------
# Task 2.2: State Machine Tests
# ---------------------------------------------------------------------------

def test_state_machine_brief_blink_does_not_trigger():
    """ARF above threshold for < 2.0s (brief blink) does NOT trigger motor."""
    sm = EEGStateMachine(arf_threshold=0.35, hold_duration_sec=2.0)

    # High ARF burst lasting 1.5s (less than 2.0s hold)
    assert not sm.update(0.60, current_time=0.0)
    assert not sm.update(0.65, current_time=1.0)
    assert not sm.update(0.55, current_time=1.5)

    # ARF drops back to focus (blink ends)
    assert not sm.update(0.10, current_time=1.6)

    # Timer should reset; state machine inactive
    assert sm.high_arf_start_time is None
    assert not sm.state_active
    assert sm.state == "FOCUS"

def test_state_machine_continuous_hold_triggers_once():
    """ARF held continuously >= 2.0s triggers ONCE on the threshold transition frame."""
    sm = EEGStateMachine(arf_threshold=0.35, hold_duration_sec=2.0)

    # Feed high ARF starting at t=0.0
    assert not sm.update(0.50, current_time=0.0)
    assert not sm.update(0.50, current_time=1.0)
    assert not sm.update(0.50, current_time=1.9)

    # Exactly 2.0s elapsed -> Triggers True!
    assert sm.update(0.50, current_time=2.0) is True
    assert sm.state_active is True
    assert sm.state == "RELAX"

    # Subsequent frames while still relaxed must NOT trigger again
    assert sm.update(0.50, current_time=2.2) is False
    assert sm.update(0.50, current_time=3.0) is False

# ---------------------------------------------------------------------------
# Task 2.3: Menu Controller Tests
# ---------------------------------------------------------------------------

def test_menu_controller_advances_every_3s():
    """Menu controller advances highlighted item every 3.0s in IDLE mode."""
    menu = MenuController(scan_interval_sec=3.0, start_time=0.0)

    assert menu.highlighted_command == "FORWARD"
    assert menu.state == "IDLE"

    # Before 3.0s: remains FORWARD
    menu.update(current_time=1.5)
    assert menu.highlighted_command == "FORWARD"

    # At 3.0s: advances to LEFT
    menu.update(current_time=3.0)
    assert menu.highlighted_command == "LEFT"

    # At 6.0s: advances to RIGHT
    menu.update(current_time=6.0)
    assert menu.highlighted_command == "RIGHT"

    # At 9.0s: advances to STOP
    menu.update(current_time=9.0)
    assert menu.highlighted_command == "STOP"

    # At 12.0s: wraps around to FORWARD
    menu.update(current_time=12.0)
    assert menu.highlighted_command == "FORWARD"

def test_menu_controller_locks_on_trigger():
    """Menu controller locks highlighted item when triggered (RELAX reached)."""
    menu = MenuController(scan_interval_sec=3.0, start_time=0.0)
    menu.update(current_time=3.0)  # advanced to LEFT (0x02)
    assert menu.highlighted_command == "LEFT"

    # State machine triggers RELAX
    cmd = menu.update(current_time=4.0, triggered=True)
    assert cmd == ("LEFT", 0x02)
    assert menu.state == "LOCKED"
    assert menu.locked_item == ("LEFT", 0x02)

    # Time advancing while LOCKED does NOT change highlighted item
    menu.update(current_time=8.0)
    assert menu.highlighted_command == "LEFT"
    assert menu.state == "LOCKED"

def test_menu_controller_resets_to_idle_stop_on_focus():
    """Menu controller resets to IDLE, sends STOP (0x00), and resumes scanning on FOCUS."""
    menu = MenuController(scan_interval_sec=3.0, start_time=0.0)
    # Lock on FORWARD
    cmd_lock = menu.update(current_time=1.0, triggered=True)
    assert cmd_lock == ("FORWARD", 0x01)
    assert menu.state == "LOCKED"

    # User returns to FOCUS (eyes open / low ARF)
    cmd_unlock = menu.update(current_time=2.5, is_focus=True)
    assert cmd_unlock == ("STOP", 0x00)
    assert menu.state == "IDLE"
    assert menu.locked_item is None

    # Resumes scanning from new baseline time
    menu.update(current_time=5.5)  # 2.5 + 3.0s = 5.5s
    assert menu.highlighted_command == "LEFT"
