import numpy as np

class EEGGenerator:
    def __init__(self, sample_rate: int = 250):
        self.sample_rate = sample_rate
        self.dt = 1.0 / sample_rate

    def generate_frame(self, duration_sec: float = 1.0, alpha_active: bool = False) -> np.ndarray:
        num_samples = int(self.sample_rate * duration_sec)
        t = np.linspace(0, duration_sec, num_samples, endpoint=False)
        
        # Baseline noise (0.5 to 30 Hz broad-spectrum random activity)
        baseline_noise = np.random.normal(0, 1.5, num_samples)
        
        if alpha_active:
            # Inject strong 10 Hz Alpha Wave (Relaxed / Eyes Closed)
            alpha_signal = 10.0 * np.sin(2 * np.pi * 10.0 * t)
            return baseline_noise + alpha_signal
        else:
            # Low amplitude activity (Focused / Eyes Open)
            return baseline_noise