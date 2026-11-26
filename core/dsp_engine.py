from typing import Optional, Tuple, Any
import numpy as np

class CalibrationResult(float):
    """
    Result of baseline calibration. Subclasses float so it functions
    directly as the classifier threshold, while also providing .baseline
    and .threshold attributes and unpacking as (baseline, threshold).
    """
    baseline: float
    threshold: float

    def __new__(cls, threshold: float, baseline: float):
        obj = super().__new__(cls, threshold)
        obj.baseline = float(baseline)
        obj.threshold = float(threshold)
        return obj

    def __iter__(self):
        yield self.baseline
        yield self.threshold

class DSPEngine:
    def __init__(self, sample_rate: int = 250, fft_size: int = 256):
        self.sample_rate = sample_rate
        self.fft_size = fft_size
        self.window = np.hanning(fft_size)
        self.baseline: Optional[float] = None
        self.threshold: Optional[float] = None

    def is_artifact(
        self,
        signal_chunk: np.ndarray,
        threshold_sigma: float = 4.0,
        baseline_threshold: Optional[float] = None
    ) -> bool:
        """
        Lightweight amplitude artifact check.
        Flags/rejects frames where max(abs(signal)) > threshold_sigma * std (default 4.0)
        or explicit high-amplitude threshold so muscle/blink spikes don't trigger motors
        without falsely rejecting normal Gaussian noise.
        """
        if len(signal_chunk) == 0:
            return False

        peak = float(np.max(np.abs(signal_chunk)))
        if baseline_threshold is not None and peak > baseline_threshold:
            return True

        std = float(np.std(signal_chunk))
        if std < 1e-6:
            return False

        return bool(peak > threshold_sigma * std)

    def check_artifact(self, signal_chunk: np.ndarray, threshold_sigma: float = 4.0) -> bool:
        """Alias for is_artifact."""
        return self.is_artifact(signal_chunk, threshold_sigma=threshold_sigma)

    def compute_psd(self, signal_chunk: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        if len(signal_chunk) < self.fft_size:
            signal_chunk = np.pad(signal_chunk, (0, self.fft_size - len(signal_chunk)))
        else:
            signal_chunk = signal_chunk[-self.fft_size:]

        # Apply Window function & compute FFT
        windowed_signal = signal_chunk * self.window
        fft_vals = np.fft.rfft(windowed_signal)
        psd = (np.abs(fft_vals) ** 2) / self.sample_rate
        freqs = np.fft.rfftfreq(self.fft_size, d=1.0/self.sample_rate)
        
        return freqs, psd

    def calculate_arf(self, freqs: np.ndarray, psd: np.ndarray, alpha_band=(8, 12)) -> float:
        # Extract power in the 8 - 12 Hz Alpha band
        alpha_mask = (freqs >= alpha_band[0]) & (freqs <= alpha_band[1])
        alpha_power = np.sum(psd[alpha_mask])
        total_power = np.sum(psd) + 1e-6  # Prevent divide-by-zero
        
        # Calculate normalized ARF ratio
        return float(alpha_power / total_power)


def calibrate_baseline(
    source: Any,
    dsp_engine: DSPEngine,
    duration_sec: float = 3.0,
    state_machine: Optional[Any] = None
) -> CalibrationResult:
    """
    Collects 3 seconds of eyes-closed frames, computes the mean alpha power
    (ARF) as baseline, and sets the classifier threshold to 0.7 * baseline.
    """
    prev_alpha = getattr(source, "alpha_active", False)
    if hasattr(source, "alpha_active"):
        source.alpha_active = True

    # Number of frames representing duration_sec (default 15 frames for 3.0s @ ~0.2s tick)
    num_frames = max(1, int(duration_sec / 0.2))
    alpha_powers = []

    for _ in range(num_frames):
        frame = source.get_frame(num_samples=dsp_engine.fft_size)
        if dsp_engine.is_artifact(frame):
            continue
        freqs, psd = dsp_engine.compute_psd(frame)
        arf = dsp_engine.calculate_arf(freqs, psd)
        alpha_powers.append(arf)

    if hasattr(source, "alpha_active"):
        source.alpha_active = prev_alpha

    baseline = float(np.mean(alpha_powers)) if alpha_powers else 0.35
    threshold = float(0.7 * baseline)

    dsp_engine.baseline = baseline
    dsp_engine.threshold = threshold

    if state_machine is not None and hasattr(state_machine, "arf_threshold"):
        state_machine.arf_threshold = threshold

    return CalibrationResult(threshold=threshold, baseline=baseline)
