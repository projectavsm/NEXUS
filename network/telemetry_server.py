import asyncio
import json
import logging
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
import uvicorn

# Suppress overly verbose uvicorn access logs in console
logging.getLogger("uvicorn.access").setLevel(logging.WARNING)

class ConnectionManager:
    """Manages active WebSocket connections for telemetry broadcasting."""

    def __init__(self):
        self.active_connections: List[WebSocket] = []
        self._lock = asyncio.Lock()

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        async with self._lock:
            self.active_connections.append(websocket)

    async def disconnect(self, websocket: WebSocket):
        async with self._lock:
            if websocket in self.active_connections:
                self.active_connections.remove(websocket)

    async def broadcast(self, message: str):
        async with self._lock:
            if not self.active_connections:
                return
            disconnected = []
            for connection in self.active_connections:
                try:
                    await connection.send_text(message)
                except Exception:
                    disconnected.append(connection)
            for dead in disconnected:
                if dead in self.active_connections:
                    self.active_connections.remove(dead)

class TelemetryServer:
    """
    FastAPI telemetry server running in a background daemon thread.
    Exposes /ws for live JSON telemetry streaming,
    /api/calibrate and /api/estop for motor/bci controls,
    and mounts dashboard/out as static files if built.
    """

    def __init__(self, host: str = "0.0.0.0", port: int = 8000):
        self.host = host
        self.port = port
        self.app = FastAPI(title="NEXUS BCI Telemetry Server")
        self.manager = ConnectionManager()
        self.loop: Optional[asyncio.AbstractEventLoop] = None
        self.thread: Optional[threading.Thread] = None
        self.server: Optional[uvicorn.Server] = None

        # Control hooks
        self.on_calibrate: Optional[Callable[[], Any]] = None
        self.on_estop: Optional[Callable[[], Any]] = None

        # Cache of most recent telemetry frame
        self.latest_telemetry: Optional[Dict[str, Any]] = None

        self._setup_routes()

    def _setup_routes(self):
        # Enable CORS for local development across devices
        self.app.add_middleware(
            CORSMiddleware,
            allow_origins=["*"],
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

        @self.app.websocket("/ws")
        async def websocket_endpoint(websocket: WebSocket):
            await self.manager.connect(websocket)
            # Send latest frame immediately upon connection if available
            if self.latest_telemetry:
                try:
                    await websocket.send_text(json.dumps(self.latest_telemetry))
                except Exception:
                    pass
            try:
                while True:
                    # Keep connection open; receive any optional client messages / pings
                    data = await websocket.receive_text()
                    if data == "ping":
                        await websocket.send_text("pong")
            except WebSocketDisconnect:
                await self.manager.disconnect(websocket)
            except Exception:
                await self.manager.disconnect(websocket)

        @self.app.post("/api/calibrate")
        async def api_calibrate():
            if self.on_calibrate:
                try:
                    res = self.on_calibrate()
                    return {"status": "ok", "message": "Calibration triggered", "result": str(res)}
                except Exception as err:
                    return JSONResponse(status_code=500, content={"status": "error", "message": str(err)})
            return {"status": "ok", "message": "Calibration requested"}

        @self.app.post("/api/estop")
        async def api_estop():
            if self.on_estop:
                try:
                    self.on_estop()
                    return {"status": "ok", "message": "Emergency STOP dispatched"}
                except Exception as err:
                    return JSONResponse(status_code=500, content={"status": "error", "message": str(err)})
            return {"status": "ok", "message": "Emergency STOP requested"}

        @self.app.get("/api/health")
        async def api_health():
            return {
                "status": "online",
                "connections": len(self.manager.active_connections),
                "timestamp": time.time(),
            }

        # Mount dashboard/out static export if present
        self.mount_dashboard()

    def mount_dashboard(self):
        dashboard_out = Path(__file__).resolve().parent.parent / "dashboard" / "out"
        if dashboard_out.exists() and dashboard_out.is_dir():
            # Check if root static is already mounted
            mounted = any(route.path == "/" for route in getattr(self.app, "routes", []))
            if not mounted:
                self.app.mount("/", StaticFiles(directory=str(dashboard_out), html=True), name="dashboard_static")

    def start(self):
        """Starts uvicorn in a daemon thread so it never blocks the 250 Hz DSP loop."""
        def run_server():
            self.loop = asyncio.new_event_loop()
            asyncio.set_event_loop(self.loop)
            config = uvicorn.Config(
                app=self.app,
                host=self.host,
                port=self.port,
                log_level="warning",
                loop="asyncio",
            )
            self.server = uvicorn.Server(config)
            self.loop.run_until_complete(self.server.serve())

        self.thread = threading.Thread(target=run_server, daemon=True, name="NEXUSTelemetryServer")
        self.thread.start()

    def broadcast(self, telemetry_frame: Dict[str, Any]):
        """
        Thread-safe broadcast of a telemetry frame to all WebSocket clients.
        Drops frame gracefully if no loop or no active connections to save CPU.
        """
        self.latest_telemetry = telemetry_frame
        if self.loop is not None and self.loop.is_running() and self.manager.active_connections:
            try:
                json_str = json.dumps(telemetry_frame)
                asyncio.run_coroutine_threadsafe(self.manager.broadcast(json_str), self.loop)
            except Exception:
                pass
