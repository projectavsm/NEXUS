from abc import ABC, abstractmethod
from typing import Optional, Any
import numpy as np
from core.signal_generator import EEGGenerator

class EEGSource(ABC):
    """Abstract base class for EEG acquisition sources."""

    @abstractmethod
    def get_frame(self, num_samples: int = 256) -> np.ndarray:
        """
        Fetches a frame of EEG samples.
        :param num_samples: Number of samples to return in the frame (default 256).
        :return: 1D numpy array of EEG voltage/amplitude samples.
        """
        pass

class SimulatedEEGSource(EEGSource):
    """
    Synthetic EEG source wrapping EEGGenerator for PC testing without physical hardware.
    """

    def __init__(self, sample_rate: int = 250, alpha_active: bool = False):
        self.sample_rate = sample_rate
        self.generator = EEGGenerator(sample_rate=sample_rate)
        self.alpha_active = alpha_active

    def get_frame(self, num_samples: int = 256, alpha_active: Optional[bool] = None) -> np.ndarray:
        """
        Generates a synthetic frame of num_samples.
        """
        is_alpha = self.alpha_active if alpha_active is None else alpha_active
        duration_sec = num_samples / self.sample_rate
        return self.generator.generate_frame(duration_sec=duration_sec, alpha_active=is_alpha)

class ADS1115EEGSource(EEGSource):
    """
    Live EEG source acquiring from Adafruit ADS1115 ADC over I2C on Raspberry Pi.
    Uses lazy imports so instantiating SimulatedEEGSource or running on Windows
    never fails if CircuitPython / Pi libraries are not installed.
    Features a 256-sample ring buffer with 128-sample (50%) overlap.
    """

    def __init__(
        self,
        address: int = 0x48,
        data_rate: int = 250,
        sample_rate: int = 250,
        analog_in_channel: Optional[Any] = None
    ):
        self.address = address
        self.data_rate = data_rate
        self.sample_rate = sample_rate
        self.buffer_size = 256
        self.step_size = 128  # 50% overlap: 128 new samples per read
        self.buffer = np.zeros(self.buffer_size, dtype=np.float32)
        self._initialized = False

        if analog_in_channel is not None:
            # Custom channel injected (e.g. for mock testing)
            self.chan = analog_in_channel
        else:
            # Lazy import inside __init__
            try:
                import board
                import busio
                import adafruit_ads1x15.ads1115 as ADS
                from adafruit_ads1x15.analog_in import AnalogIn
            except ImportError as err:
                raise ImportError(
                    "ADS1115 hardware dependencies (board, busio, adafruit_ads1x15) not found. "
                    "Ensure Adafruit CircuitPython ADS1x15 is installed on Raspberry Pi."
                ) from err

            self.i2c = busio.I2C(board.SCL, board.SDA)
            self.ads = ADS.ADS1115(self.i2c, address=self.address, data_rate=self.data_rate)
            self.chan = AnalogIn(self.ads, ADS.P0)

    def read_raw_sample(self) -> float:
        """Reads a single voltage sample from ADS1115 channel P0."""
        return float(self.chan.voltage)

    def get_frame(self, num_samples: int = 256) -> np.ndarray:
        """
        Reads samples into a 256-sample ring buffer with 128-sample (50%) overlap.
        Returns a frame of length num_samples (default 256).
        """
        import time
        dt = 1.0 / self.sample_rate

        if not self._initialized:
            # Fill the initial 256-sample buffer
            for i in range(self.buffer_size):
                self.buffer[i] = self.read_raw_sample()
                time.sleep(dt)
            self._initialized = True
        else:
            # Read 128 new samples for 50% overlap
            new_samples = np.empty(self.step_size, dtype=np.float32)
            for i in range(self.step_size):
                new_samples[i] = self.read_raw_sample()
                time.sleep(dt)
            # Shift buffer left by 128 and append new samples
            self.buffer = np.roll(self.buffer, -self.step_size)
            self.buffer[-self.step_size:] = new_samples

        if num_samples == self.buffer_size:
            return self.buffer.copy()
        elif num_samples < self.buffer_size:
            return self.buffer[-num_samples:].copy()
        else:
            return np.pad(self.buffer, (num_samples - self.buffer_size, 0))
