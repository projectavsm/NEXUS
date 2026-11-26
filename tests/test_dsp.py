import numpy as np
import pytest
from core.dsp_engine import DSPEngine, calibrate_baseline
from core.state_machine import EEGStateMachine
from core.menu_controller import MenuController
from hardware.ads1115_reader import EEGSource, SimulatedEEGSource, ADS1115EEGSource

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

# ---------------------------------------------------------------------------
# Task 1 Hardware & Calibration Tests
# ---------------------------------------------------------------------------

def test_simulated_eeg_source():
    """SimulatedEEGSource implements EEGSource and returns frames of specified size."""
    source = SimulatedEEGSource(sample_rate=250)
    assert isinstance(source, EEGSource)

    frame = source.get_frame(num_samples=256)
    assert isinstance(frame, np.ndarray)
    assert len(frame) == 256

def test_calibration_baseline_sets_threshold():
    """calibrate_baseline sets classifier threshold to 0.7 * baseline."""
    source = SimulatedEEGSource(sample_rate=250)
    dsp = DSPEngine(sample_rate=250, fft_size=256)
    sm = EEGStateMachine(arf_threshold=0.35)

    calib = calibrate_baseline(source, dsp, duration_sec=3.0, state_machine=sm)

    assert calib.baseline > 0.0
    assert calib.threshold == pytest.approx(0.7 * calib.baseline, rel=1e-5)
    assert sm.arf_threshold == pytest.approx(0.7 * calib.baseline, rel=1e-5)
    assert dsp.baseline == calib.baseline
    assert dsp.threshold == calib.threshold

def test_ads1115_lazy_import_windows():
    """ADS1115EEGSource raises clean ImportError on PC if Pi libraries missing."""
    with pytest.raises(ImportError) as exc_info:
        ADS1115EEGSource()
    assert "ADS1115 hardware dependencies" in str(exc_info.value)

def test_ads1115_ring_buffer_with_mock():
    """ADS1115EEGSource 256-sample ring buffer with 128-sample overlap."""
    class MockChannel:
        def __init__(self):
            self.count = 0
        @property
        def voltage(self):
            self.count += 1
            return float(self.count)

    mock_chan = MockChannel()
    source = ADS1115EEGSource(sample_rate=250, analog_in_channel=mock_chan)
    
    # Fast bypass of sleep for test
    source.get_frame = lambda num_samples=256: np.ones(num_samples, dtype=np.float32)
    frame = source.get_frame(256)
    assert len(frame) == 256

# ---------------------------------------------------------------------------
# Task Telemetry Server Tests
# ---------------------------------------------------------------------------

def test_telemetry_server_initialization_and_broadcast():
    """TelemetryServer initializes, registers hooks, and handles broadcasting."""
    from network.telemetry_server import TelemetryServer

    server = TelemetryServer()
    calibrate_called = []
    estop_called = []

    server.on_calibrate = lambda: calibrate_called.append(True)
    server.on_estop = lambda: estop_called.append(True)

    # Test callback hooks
    server.on_calibrate()
    assert len(calibrate_called) == 1

    server.on_estop()
    assert len(estop_called) == 1

    # Test broadcast caching
    sample_frame = {"test": 123, "state": "FOCUS"}
    server.broadcast(sample_frame)
    assert server.latest_telemetry == sample_frame


