from typing import Optional, Tuple

class MenuController:
    ITEMS = [
        ("FORWARD", 0x01),
        ("LEFT", 0x02),
        ("RIGHT", 0x03),
        ("STOP", 0x00),
    ]

    def __init__(self, scan_interval_sec: float = 3.0, start_time: Optional[float] = None):
        self.items = list(self.ITEMS)
        self.scan_interval_sec = scan_interval_sec
        self.current_index = 0
        self.last_advance_time = start_time
        self.state = "IDLE"  # "IDLE" or "LOCKED"
        self.locked_item: Optional[Tuple[str, int]] = None

    @property
    def highlighted_item(self) -> Tuple[str, int]:
        return self.items[self.current_index]

    @property
    def highlighted_command(self) -> str:
        return self.items[self.current_index][0]

    @property
    def highlighted_code(self) -> int:
        return self.items[self.current_index][1]

    def advance(self, current_time: Optional[float] = None) -> Tuple[str, int]:
        """Advances highlighted item to next in order."""
        self.current_index = (self.current_index + 1) % len(self.items)
        if current_time is not None:
            self.last_advance_time = current_time
        return self.highlighted_item

    def lock(self) -> Tuple[str, int]:
        """Locks the highlighted command and returns it for dispatch."""
        self.state = "LOCKED"
        self.locked_item = self.items[self.current_index]
        return self.locked_item

    def unlock(self, current_time: Optional[float] = None) -> Tuple[str, int]:
        """Unlocks to IDLE, sends STOP (0x00), and resumes scanning."""
        self.state = "IDLE"
        self.locked_item = None
        if current_time is not None:
            self.last_advance_time = current_time
        return ("STOP", 0x00)

    def on_trigger(self) -> Optional[Tuple[str, int]]:
        """Handles state machine trigger (RELAX held)."""
        if self.state == "IDLE":
            return self.lock()
        return None

    def on_focus(self, current_time: Optional[float] = None) -> Optional[Tuple[str, int]]:
        """Handles return to FOCUS (eyes open / ARF below threshold)."""
        if self.state == "LOCKED":
            return self.unlock(current_time=current_time)
        return None

    def update(
        self,
        current_time: float,
        triggered: bool = False,
        is_focus: bool = False
    ) -> Optional[Tuple[str, int]]:
        """
        Periodic update logic:
        1. When user returns to FOCUS while LOCKED: unlock, send STOP, resume IDLE scanning.
        2. When state machine triggers (RELAX reached): lock highlighted command and return it.
        3. While IDLE: advance highlighted item every scan_interval_sec.
        Returns (command, code) if a command should be dispatched, otherwise None.
        """
        if self.last_advance_time is None:
            self.last_advance_time = current_time

        # 1. Return to FOCUS while locked
        if is_focus and self.state == "LOCKED":
            return self.unlock(current_time=current_time)

        # 2. State machine triggers RELAX hold
        if triggered and self.state == "IDLE":
            return self.lock()

        # 3. Timed directional scanning while IDLE
        if self.state == "IDLE":
            if (current_time - self.last_advance_time) >= self.scan_interval_sec:
                self.advance(current_time=current_time)

        return None
