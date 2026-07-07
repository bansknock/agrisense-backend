
"""
AgriSense Pro — FastAPI Backend
Run: uvicorn main:app --reload --port 8000
"""
 
import asyncio
import json
import random
import math
from datetime import datetime, time
from typing import List, Optional
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
 
app = FastAPI(title="AgriSense Pro API", version="1.0.0")
 
# ── CORS (allow the HTML frontend to call the API) ──────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)
 
# ════════════════════════════════════════════════════════════════
#  IN-MEMORY STATE  (replace with DB later)
# ════════════════════════════════════════════════════════════════
 
sensor_state = {
    "temp":  28.4,
    "hum":   72.0,
    "uv":    6.2,
    "soil":  64.0,
    "ph":    6.8,
    "batt":  87.0,
}
 
# Once real ESP32 data arrives, stop overwriting it with fake/simulated drift
last_real_data_at: Optional[datetime] = None
REAL_DATA_TIMEOUT_SEC = 30  # if no ESP32 data for 30s, fall back to simulation
 
pumps = [
    {"id": "P-01", "label": "Main Field Pump",  "zone": "Zone A", "on": True,  "flow": 82},
    {"id": "P-02", "label": "Drip Line Pump",   "zone": "Zone B", "on": False, "flow": 0},
    {"id": "P-03", "label": "Sprinkler Pump",   "zone": "Zone C", "on": True,  "flow": 55},
]
 
alerts: List[dict] = [
    {"type": "ok",   "msg": "System initialized · All sensors online",     "time": datetime.now().strftime("%H:%M:%S")},
    {"type": "ok",   "msg": "Backend API connected · WebSocket ready",      "time": datetime.now().strftime("%H:%M:%S")},
    {"type": "warn", "msg": "Humidity above 70% · Monitor for fungal risk", "time": datetime.now().strftime("%H:%M:%S")},
]
 
schedule = [
    {"time": "06:00", "label": "Morning Irrigation", "zone": "Zone A + B", "duration": 30},
    {"time": "12:00", "label": "Midday Check",        "zone": "All Zones",   "duration": 10},
    {"time": "17:00", "label": "Evening Irrigation",  "zone": "Zone C",      "duration": 20},
    {"time": "20:00", "label": "Night Sensor Sync",   "zone": "All Zones",   "duration": 5},
]
 
# ════════════════════════════════════════════════════════════════
#  PYDANTIC MODELS
# ════════════════════════════════════════════════════════════════
 
class PumpCommand(BaseModel):
    on: bool
 
class ScheduleItem(BaseModel):
    time: str
    label: str
    zone: str
    duration: int
 
class AlertIn(BaseModel):
    type: str   # "ok" | "warn" | "err"
    msg:  str
 
class SensorIn(BaseModel):
    """Payload sent by the ESP32. All fields optional — only send what you have."""
    temp: Optional[float] = None
    hum:  Optional[float] = None
    uv:   Optional[float] = None
    soil: Optional[float] = None
    ph:   Optional[float] = None
    batt: Optional[float] = None
 
# ════════════════════════════════════════════════════════════════
#  WEBSOCKET MANAGER
# ════════════════════════════════════════════════════════════════
 
class ConnectionManager:
    def __init__(self):
        self.active: List[WebSocket] = []
 
    async def connect(self, ws: WebSocket):
        await ws.accept()
        self.active.append(ws)
 
    def disconnect(self, ws: WebSocket):
        self.active.remove(ws)
 
    async def broadcast(self, data: dict):
        dead = []
        for ws in self.active:
            try:
                await ws.send_json(data)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.active.remove(ws)
 
manager = ConnectionManager()
 
# ════════════════════════════════════════════════════════════════
#  SENSOR SIMULATION  (replace with real hardware reads)
# ════════════════════════════════════════════════════════════════
 
def _simulate_sensors():
    """Drift sensor values slightly to mimic live hardware.
    Skipped entirely if real ESP32 data arrived recently."""
    if last_real_data_at is not None:
        elapsed = (datetime.now() - last_real_data_at).total_seconds()
        if elapsed < REAL_DATA_TIMEOUT_SEC:
            return  # real hardware is feeding us data, don't fake it
    sensor_state["temp"]  = round(max(20, min(45, sensor_state["temp"]  + random.uniform(-0.3, 0.3))), 1)
    sensor_state["hum"]   = round(max(30, min(99, sensor_state["hum"]   + random.uniform(-0.5, 0.5))), 1)
    sensor_state["uv"]    = round(max(0,  min(11, sensor_state["uv"]    + random.uniform(-0.2, 0.2))), 1)
    sensor_state["soil"]  = round(max(10, min(99, sensor_state["soil"]  + random.uniform(-0.4, 0.4))), 1)
    sensor_state["ph"]    = round(max(4,  min(9,  sensor_state["ph"]    + random.uniform(-0.02, 0.02))), 2)
    sensor_state["batt"]  = round(max(5,  min(100, sensor_state["batt"] + random.uniform(-0.1, 0.2))), 1)
 
def _check_alerts():
    """Auto-generate alerts based on thresholds."""
    now = datetime.now().strftime("%H:%M:%S")
    if sensor_state["temp"] > 38:
        alerts.insert(0, {"type": "err",  "msg": f"High temperature: {sensor_state['temp']}°C — consider shade nets", "time": now})
    if sensor_state["soil"] < 30:
        alerts.insert(0, {"type": "warn", "msg": f"Low soil moisture: {sensor_state['soil']}% — irrigation recommended", "time": now})
    if sensor_state["uv"] > 9:
        alerts.insert(0, {"type": "warn", "msg": f"Very high UV: {sensor_state['uv']} — protect crops & workers", "time": now})
    # keep max 20 alerts
    while len(alerts) > 20:
        alerts.pop()
 
async def sensor_broadcast_loop():
    """Push live sensor data to all WebSocket clients every 3 seconds."""
    while True:
        await asyncio.sleep(3)
        _simulate_sensors()
        _check_alerts()
        await manager.broadcast({
            "event":   "sensor_update",
            "sensors": sensor_state,
            "pumps":   pumps,
            "alerts":  alerts[:6],
            "ts":      datetime.now().strftime("%H:%M:%S"),
        })
 
# ════════════════════════════════════════════════════════════════
#  STARTUP
# ════════════════════════════════════════════════════════════════
 
@app.on_event("startup")
async def startup_event():
    asyncio.create_task(sensor_broadcast_loop())
 
# ════════════════════════════════════════════════════════════════
#  REST ENDPOINTS
# ════════════════════════════════════════════════════════════════
 
@app.get("/")
def root():
    return {"status": "AgriSense Pro API running", "docs": "/docs"}
 
# ── Sensors ──────────────────────────────────────────────────────
@app.get("/api/sensors")
def get_sensors():
    return {"sensors": sensor_state, "ts": datetime.now().isoformat()}
 
@app.post("/api/sensor-update")
async def sensor_update(data: SensorIn):
    """
    ESP32 posts real readings here, e.g.:
    POST /api/sensor-update
    { "temp": 29.1, "hum": 68.5, "soil": 45.2 }
 
    Only send the fields you actually have — omitted fields keep their
    last known value. This also pauses the fake simulator (see
    REAL_DATA_TIMEOUT_SEC) so real hardware data isn't overwritten.
    """
    global last_real_data_at
    incoming = data.dict(exclude_unset=True, exclude_none=True)
    if not incoming:
        raise HTTPException(400, "No sensor fields provided")
 
    sensor_state.update(incoming)
    last_real_data_at = datetime.now()
 
    _check_alerts()
 
    # Push straight to the dashboard immediately, don't wait for the 3s loop
    await manager.broadcast({
        "event":   "sensor_update",
        "sensors": sensor_state,
        "pumps":   pumps,
        "alerts":  alerts[:6],
        "ts":      datetime.now().strftime("%H:%M:%S"),
    })
 
    return {"status": "ok", "sensors": sensor_state}
 
# ── Pumps ────────────────────────────────────────────────────────
@app.get("/api/pumps")
def get_pumps():
    return {"pumps": pumps}
 
@app.patch("/api/pumps/{pump_id}")
def control_pump(pump_id: str, cmd: PumpCommand):
    pump = next((p for p in pumps if p["id"] == pump_id), None)
    if not pump:
        raise HTTPException(404, f"Pump {pump_id} not found")
    pump["on"]   = cmd.on
    pump["flow"] = round(random.uniform(50, 90), 1) if cmd.on else 0
    msg = f"Pump {pump_id} ({pump['zone']}) turned {'ON' if cmd.on else 'OFF'} via API"
    alerts.insert(0, {"type": "ok" if cmd.on else "warn", "msg": msg, "time": datetime.now().strftime("%H:%M:%S")})
    return {"pump": pump, "alert": msg}
 
@app.post("/api/pumps/all-on")
def all_pumps_on():
    for p in pumps:
        p["on"]   = True
        p["flow"] = round(random.uniform(50, 90), 1)
    alerts.insert(0, {"type": "ok", "msg": "All pumps activated via API", "time": datetime.now().strftime("%H:%M:%S")})
    return {"pumps": pumps}
 
@app.post("/api/pumps/all-off")
def all_pumps_off():
    for p in pumps:
        p["on"]   = False
        p["flow"] = 0
    alerts.insert(0, {"type": "warn", "msg": "All pumps deactivated via API", "time": datetime.now().strftime("%H:%M:%S")})
    return {"pumps": pumps}
 
@app.post("/api/pumps/auto")
def auto_mode():
    for i, p in enumerate(pumps):
        p["on"]   = sensor_state["soil"] < 60 or i == 0
        p["flow"] = round(random.uniform(60, 90), 1) if p["on"] else 0
    alerts.insert(0, {"type": "ok", "msg": "Auto-irrigation engaged based on soil moisture", "time": datetime.now().strftime("%H:%M:%S")})
    return {"pumps": pumps}
 
# ── Alerts ───────────────────────────────────────────────────────
@app.get("/api/alerts")
def get_alerts():
    return {"alerts": alerts[:10]}
 
@app.post("/api/alerts")
def add_alert(alert: AlertIn):
    entry = {"type": alert.type, "msg": alert.msg, "time": datetime.now().strftime("%H:%M:%S")}
    alerts.insert(0, entry)
    return entry
 
# ── Schedule ─────────────────────────────────────────────────────
@app.get("/api/schedule")
def get_schedule():
    return {"schedule": schedule}
 
@app.post("/api/schedule")
def add_schedule(item: ScheduleItem):
    schedule.append(item.dict())
    schedule.sort(key=lambda x: x["time"])
    return {"schedule": schedule}
 
@app.delete("/api/schedule/{index}")
def delete_schedule(index: int):
    if index < 0 or index >= len(schedule):
        raise HTTPException(404, "Schedule item not found")
    removed = schedule.pop(index)
    return {"removed": removed, "schedule": schedule}
 
# ════════════════════════════════════════════════════════════════
#  WEBSOCKET  /ws
# ════════════════════════════════════════════════════════════════
 
@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await manager.connect(ws)
    # Send full state immediately on connect
    await ws.send_json({
        "event":    "connected",
        "sensors":  sensor_state,
        "pumps":    pumps,
        "alerts":   alerts[:6],
        "schedule": schedule,
        "ts":       datetime.now().strftime("%H:%M:%S"),
    })
    try:
        while True:
            # Accept commands from the frontend over WebSocket
            raw = await ws.receive_text()
            try:
                msg = json.loads(raw)
                cmd = msg.get("cmd")
 
                if cmd == "pump_toggle":
                    pid  = msg["pump_id"]
                    pump = next((p for p in pumps if p["id"] == pid), None)
                    if pump:
                        pump["on"]   = not pump["on"]
                        pump["flow"] = round(random.uniform(50, 90), 1) if pump["on"] else 0
                        alerts.insert(0, {
                            "type": "ok" if pump["on"] else "warn",
                            "msg":  f"Pump {pid} toggled {'ON' if pump['on'] else 'OFF'}",
                            "time": datetime.now().strftime("%H:%M:%S"),
                        })
 
                elif cmd == "all_on":
                    for p in pumps:
                        p["on"]   = True
                        p["flow"] = round(random.uniform(50, 90), 1)
 
                elif cmd == "all_off":
                    for p in pumps:
                        p["on"]   = False
                        p["flow"] = 0
 
                elif cmd == "auto":
                    for i, p in enumerate(pumps):
                        p["on"]   = sensor_state["soil"] < 60 or i == 0
                        p["flow"] = round(random.uniform(60, 90), 1) if p["on"] else 0
 
                # Broadcast updated state to all clients
                await manager.broadcast({
                    "event":   "state_update",
                    "sensors": sensor_state,
                    "pumps":   pumps,
                    "alerts":  alerts[:6],
                    "ts":      datetime.now().strftime("%H:%M:%S"),
                })
 
            except (json.JSONDecodeError, KeyError):
                await ws.send_json({"event": "error", "msg": "Invalid command"})
 
    except WebSocketDisconnect:
        manager.disconnect(ws)
 



