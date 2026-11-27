#!/usr/bin/env python3
"""
NEXUS BCI System Unified Launcher
Cross-platform entry point for Windows and Raspberry Pi OS (Linux).
"""

import argparse
import os
import platform
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
DASHBOARD_DIR = ROOT_DIR / "dashboard"
DASHBOARD_OUT = DASHBOARD_DIR / "out"

spawned_processes = []
shutdown_requested = False

def get_lan_ip() -> str:
    """Auto-detects the machine's primary LAN IPv4 address."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"

def is_port_free(port: int, host: str = "0.0.0.0") -> bool:
    """Verifies that the target network port is available for binding."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex((host if host != "0.0.0.0" else "127.0.0.1", port)) != 0

def check_i2c_hardware():
    """On Linux/Pi, checks that /dev/i2c-1 exists and is accessible."""
    if platform.system() == "Linux":
        i2c_path = Path("/dev/i2c-1")
        if not i2c_path.exists() or not os.access(str(i2c_path), os.R_OK | os.W_OK):
            print("\n[ERROR] I2C device /dev/i2c-1 not found or inaccessible!")
            print("Please enable I2C via: sudo raspi-config -> Interface Options -> I2C, then reboot.\n")
            sys.exit(1)

def shutdown_all():
    """Shuts down all spawned child processes and exits immediately."""
    print("\n[NEXUS] Initiating clean shutdown...")
    for proc in spawned_processes:
        if proc.poll() is None:
            if os.name == "nt":
                try:
                    subprocess.run(
                        ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        check=False,
                    )
                except Exception:
                    try:
                        proc.kill()
                    except Exception:
                        pass
            else:
                try:
                    pgid = os.getpgid(proc.pid)
                    os.killpg(pgid, signal.SIGTERM)
                except Exception:
                    try:
                        proc.kill()
                    except Exception:
                        pass
    print("[NEXUS] Shutdown complete.")
    os._exit(0)

def sigint_handler(sig, frame):
    """Signal handler that flags immediate shutdown on Ctrl+C."""
    global shutdown_requested
    shutdown_requested = True
    shutdown_all()

def stream_pipe(pipe, prefix: str):
    """Streams output lines with a clean prefix."""
    try:
        for line in iter(pipe.readline, ""):
            if not line:
                break
            print(f"{prefix} {line.rstrip()}", flush=True)
    except Exception:
        pass
    finally:
        try:
            pipe.close()
        except Exception:
            pass

def main():
    global shutdown_requested
    parser = argparse.ArgumentParser(
        description="NEXUS BCI Unified System Launcher (Windows & Raspberry Pi OS)"
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--live",
        action="store_true",
        help="Raspberry Pi 5 / Live Hardware mode (serves static dashboard on port 8000, no Node.js required)"
    )
    group.add_argument(
        "--sim",
        action="store_true",
        help="PC Simulation mode (serves static dashboard on port 8000, default)"
    )
    group.add_argument(
        "--dev",
        action="store_true",
        help="Developer mode (runs backend on port 8000 and Next.js hot-reload dev server on port 3000)"
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8000,
        help="Backend telemetry port (default 8000)"
    )

    args = parser.parse_args()

    is_live = args.live
    is_dev = args.dev
    mode_name = "LIVE (Raspberry Pi 5)" if is_live else ("DEVELOPER (Hot Reload)" if is_dev else "SIMULATION (PC Static)")

    lan_ip = get_lan_ip()

    print("==================================================================")
    print("                 NEXUS BCI Unified Launcher                       ")
    print("==================================================================")
    print(f"[NEXUS] Target Mode : {mode_name}")
    print(f"[NEXUS] LAN IPv4    : {lan_ip}")
    print(f"[NEXUS] Python Exec : {sys.executable}")

    # 1. Pre-flight Checks
    if is_live:
        check_i2c_hardware()
        print("[NEXUS] Pre-flight  : /dev/i2c-1 hardware verified.")

    # Port checks
    if not is_port_free(args.port):
        print(f"\n[ERROR] Port {args.port} is already in use! Close the conflicting application and retry.\n")
        sys.exit(1)

    if is_dev and not is_port_free(3000):
        print("\n[ERROR] Port 3000 is already in use! Required for Next.js dev server. Free port 3000 and retry.\n")
        sys.exit(1)

    # Static export verification for non-dev modes
    if not is_dev:
        if not (DASHBOARD_OUT / "index.html").exists():
            print("\n[WARNING] dashboard/out/index.html not found! Static dashboard will not be served.")
            print("Run 'cd dashboard && pnpm build' to compile the static export.\n")

    # URL Banner
    if is_dev:
        print(f"[NEXUS] Dashboard UI: http://{lan_ip}:3000 (Local: http://localhost:3000)")
        print(f"[NEXUS] Backend WS  : http://{lan_ip}:{args.port} (Local: http://localhost:{args.port})")
    else:
        print(f"[NEXUS] Dashboard UI: http://{lan_ip}:{args.port} (Local: http://localhost:{args.port})")
    print("==================================================================\n")

    # Signal handlers
    signal.signal(signal.SIGINT, sigint_handler)
    signal.signal(signal.SIGTERM, sigint_handler)

    is_win = os.name == "nt"
    extra_flags = {}
    if is_win:
        extra_flags["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        extra_flags["start_new_session"] = True

    try:
        if is_dev:
            # Check pnpm availability
            pnpm_bin = shutil.which("pnpm.cmd") if is_win else shutil.which("pnpm")
            if not pnpm_bin:
                pnpm_bin = "pnpm"

            # 1. Spawn Backend
            backend_cmd = [sys.executable, str(ROOT_DIR / "main.py"), "--sim", "--port", str(args.port)]
            backend_proc = subprocess.Popen(
                backend_cmd,
                cwd=str(ROOT_DIR),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1,
                **extra_flags
            )
            spawned_processes.append(backend_proc)

            # 2. Spawn Dashboard dev server
            dash_cmd = [pnpm_bin, "dev"]
            dash_proc = subprocess.Popen(
                dash_cmd,
                cwd=str(DASHBOARD_DIR),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1,
                shell=is_win,
                **extra_flags
            )
            spawned_processes.append(dash_proc)

            # Threaded streamers (daemon threads, never joined)
            t1 = threading.Thread(target=stream_pipe, args=(backend_proc.stdout, "[BACKEND]"), daemon=True)
            t2 = threading.Thread(target=stream_pipe, args=(backend_proc.stderr, "[BACKEND ERR]"), daemon=True)
            t3 = threading.Thread(target=stream_pipe, args=(dash_proc.stdout, "[DASHBOARD]"), daemon=True)
            t4 = threading.Thread(target=stream_pipe, args=(dash_proc.stderr, "[DASHBOARD ERR]"), daemon=True)

            for t in (t1, t2, t3, t4):
                t.start()

            # Non-blocking polling loop
            while not shutdown_requested:
                if backend_proc.poll() is not None:
                    print(f"[NEXUS] Backend process exited with code {backend_proc.returncode}.")
                    break
                if dash_proc.poll() is not None:
                    print(f"[NEXUS] Dashboard process exited with code {dash_proc.returncode}.")
                    break
                time.sleep(0.2)

        else:
            # Static Single-Process Mode (--sim or --live)
            main_cmd = [sys.executable, str(ROOT_DIR / "main.py")]
            if is_live:
                main_cmd.append("--live")
            else:
                main_cmd.append("--sim")
            main_cmd.extend(["--port", str(args.port)])

            backend_proc = subprocess.Popen(
                main_cmd,
                cwd=str(ROOT_DIR),
                **extra_flags
            )
            spawned_processes.append(backend_proc)

            # Non-blocking polling loop (avoids blocking proc.wait())
            while not shutdown_requested:
                if backend_proc.poll() is not None:
                    break
                time.sleep(0.2)

    except KeyboardInterrupt:
        pass
    finally:
        shutdown_all()

if __name__ == "__main__":
    main()
