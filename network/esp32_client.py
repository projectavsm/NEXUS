import time
from typing import Optional, Union, Tuple, List, Dict, Any
import requests

class ESP32Client:
    def __init__(self, esp32_ip: str = "192.168.4.1", timeout_sec: float = 0.5):
        self.esp32_ip = esp32_ip
        self.base_url = f"http://{esp32_ip}/command"
        self.timeout = timeout_sec

        # Telemetry & Health Tracking
        self.online: bool = False
        self.latency_ms: float = 0.0
        self.watchdog_ok: bool = True
        self.dist_cm: Optional[int] = None
        self.emergency_brake: bool = False
        self.packet_log: List[str] = []

    def _add_log(self, entry: str):
        timestamp_str = time.strftime("%H:%M:%S")
        self.packet_log.append(f"[{timestamp_str}] {entry}")
        if len(self.packet_log) > 60:
            self.packet_log.pop(0)

    def get_status(self) -> Dict[str, Any]:
        """Returns the ESP32 status block matching telemetry schema."""
        return {
            "online": self.online,
            "ip": self.esp32_ip,
            "latency_ms": self.latency_ms,
            "watchdog_ok": self.watchdog_ok,
            "dist_cm": self.dist_cm,
            "emergency_brake": self.emergency_brake,
        }

    def send_command(self, command: Union[str, Tuple[str, int]], code: Optional[int] = None) -> bool:
        """
        Sends an HTTP POST request with command name and hex code to the ESP32 endpoint.
        Payload format: {"command": "FORWARD", "code": 1}
        """
        if isinstance(command, tuple):
            command_str, code_val = command[0], command[1]
        else:
            command_str = command
            code_val = code

        payload = {"command": command_str}
        if code_val is not None:
            payload["code"] = code_val
        # Backwards compatibility for legacy servers
        payload["action"] = command_str

        code_label = f" (0x{code_val:02X})" if code_val is not None else ""
        self._add_log(f"TX -> POST /command {payload}")

        start_time = time.perf_counter()
        try:
            print(f"[NETWORK] Sending command '{command_str}'{code_label} to ESP32 at {self.base_url}...")
            # For local testing without physical ESP32, this will timeout gracefully
            response = requests.post(self.base_url, json=payload, timeout=self.timeout)
            elapsed_ms = round((time.perf_counter() - start_time) * 1000.0, 1)
            self.latency_ms = elapsed_ms
            self.online = True

            if response.status_code == 200:
                print(f"[NETWORK] Command '{command_str}'{code_label} ACK received.")
                self.emergency_brake = False
                self._add_log(f"RX <- 200 OK: {response.text.strip()} ({elapsed_ms}ms)")
                return True
            elif response.status_code == 409:
                self.emergency_brake = True
                self._add_log(f"RX <- 409 BLOCKED: Ultrasonic obstacle brake active! ({elapsed_ms}ms)")
                return False
            else:
                self._add_log(f"RX <- {response.status_code} Error: {response.text.strip()} ({elapsed_ms}ms)")
                print(f"[NETWORK] ESP32 returned status code {response.status_code}")
                return False
        except requests.exceptions.RequestException as err:
            self.online = False
            self.latency_ms = 0.0
            print(f"[MOCK NETWORK] Could not connect to ESP32 (Offline Mode). Command '{command_str}'{code_label} logged locally.")
            self._add_log(f"RX <- [OFFLINE MODE] Command '{command_str}' logged locally (unreachable)")
            return False

