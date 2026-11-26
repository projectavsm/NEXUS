from typing import Optional, Tuple
import numpy as np

class DSPEngine:
    def __init__(self, sample_rate: int = 250, fft_size: int = 256):
        self.sample_rate = sample_rate
        self.fft_size = fft_size
        self.window = np.hanning(fft_size)

    def is_artifact(
        self,
        signal_chunk: np.ndarray,
        threshold_sigma: float = 3.0,
        baseline_threshold: Optional[float] = None
    ) -> bool:
        """
        Lightweight 3-sigma amplitude artifact check.
        Flags/rejects frames where max(abs(signal)) > threshold_sigma * std
        (or baseline threshold) so muscle/blink spikes don't trigger motors.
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

    def check_artifact(self, signal_chunk: np.ndarray, threshold_sigma: float = 3.0) -> bool:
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