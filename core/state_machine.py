import time
from typing import Optional

class EEGStateMachine:
    def __init__(self, arf_threshold: float = 0.35, hold_duration_sec: float = 2.0):
        self.arf_threshold = arf_threshold
        self.hold_duration_sec = hold_duration_sec
        
        self.high_arf_start_time = None
        self.state_active = False

    @property
    def state(self) -> str:
        return "RELAX" if self.state_active else "FOCUS"

    @property
    def is_relax(self) -> bool:
        return self.state_active

    @property
    def is_focus(self) -> bool:
        return not self.state_active

    def update(self, current_arf: float, current_time: Optional[float] = None) -> bool:
        """
        Evaluates current ARF against threshold and hysteresis timer.
        Returns True ONLY on the frame where state transitions to TRIGGERED.
        """
        if current_time is None:
            current_time = time.time()

        if current_arf >= self.arf_threshold:
            # First frame exceeding threshold
            if self.high_arf_start_time is None:
                self.high_arf_start_time = current_time

            elapsed = current_time - self.high_arf_start_time

            # Threshold held continuously for target duration
            if elapsed >= self.hold_duration_sec and not self.state_active:
                self.state_active = True
                return True  # Trigger Event
        else:
            # Reset hysteresis timer if ARF drops below threshold
            self.high_arf_start_time = None
            self.state_active = False

        return False