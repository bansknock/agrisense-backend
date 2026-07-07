# AgriSense Pro — Backend

FastAPI backend for the AgriSense Pro Smart Farm Dashboard.

## Folder Structure
```
agrisense-backend/
├── main.py                     ← FastAPI app
├── requirements.txt
└── smart-farm-dashboard.html   ← Updated frontend (WebSocket enabled)
```

## Quick Start

### 1. Install dependencies
```bash
pip install -r requirements.txt
```

### 2. Run the server
```bash
uvicorn main:app --reload --port 8000
```

### 3. Open the dashboard
Open `smart-farm-dashboard.html` in your browser.  
The green **"API CONNECTED"** badge appears in the bottom-right when the WebSocket is live.

---

## REST API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/sensors` | Latest sensor readings |
| GET | `/api/pumps` | All pump states |
| PATCH | `/api/pumps/{id}` | Turn pump on/off (body: `{"on": true}`) |
| POST | `/api/pumps/all-on` | Activate all pumps |
| POST | `/api/pumps/all-off` | Deactivate all pumps |
| POST | `/api/pumps/auto` | Auto-mode based on soil moisture |
| GET | `/api/alerts` | Recent alert log |
| POST | `/api/alerts` | Add a manual alert |
| GET | `/api/schedule` | Irrigation schedule |
| POST | `/api/schedule` | Add a schedule entry |
| DELETE | `/api/schedule/{index}` | Delete a schedule entry |

Interactive API docs: **http://localhost:8000/docs**

---

## WebSocket `/ws`

Connect to `ws://localhost:8000/ws` for live push updates every 3 seconds.

### Incoming events (server → client)
```json
{
  "event": "sensor_update",
  "sensors": { "temp": 28.4, "hum": 72, "uv": 6.2, "soil": 64, "ph": 6.8, "batt": 87 },
  "pumps": [...],
  "alerts": [...],
  "ts": "14:32:05"
}
```

### Commands (client → server)
```json
{ "cmd": "pump_toggle", "pump_id": "P-01" }
{ "cmd": "all_on" }
{ "cmd": "all_off" }
{ "cmd": "auto" }
```

---

## Next Steps (Production)

- Replace `_simulate_sensors()` with real hardware reads (GPIO, MQTT, Modbus)
- Add PostgreSQL with SQLAlchemy for historical data
- Add JWT authentication (`python-jose`)
- Add MQTT broker integration (mosquitto + `paho-mqtt`)
- Deploy with Docker + nginx
