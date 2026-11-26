import requests

from typing import Optional, Union, Tuple
import requests

class ESP32Client:
    def __init__(self, esp32_ip: str = "192.168.4.1", timeout_sec: float = 0.5):
        self.base_url = f"http://{esp32_ip}/command"
        self.timeout = timeout_sec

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
        try:
            print(f"[NETWORK] Sending command '{command_str}'{code_label} to ESP32 at {self.base_url}...")
            # For local testing without physical ESP32, this will timeout gracefully
            response = requests.post(self.base_url, json=payload, timeout=self.timeout)
            if response.status_code == 200:
                print(f"[NETWORK] Command '{command_str}'{code_label} ACK received.")
                return True
            else:
                print(f"[NETWORK] ESP32 returned status code {response.status_code}")
                return False
        except requests.exceptions.RequestException:
            print(f"[MOCK NETWORK] Could not connect to ESP32 (Offline Mode). Command '{command_str}'{code_label} logged locally.")
            return False
