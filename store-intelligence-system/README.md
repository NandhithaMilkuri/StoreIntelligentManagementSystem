# ◈ Store Intelligence System

> **AI-powered retail analytics platform for Brigade Road, Bangalore (ST1008)**
> Real-time CCTV processing · YOLOv8 person detection · Zone analytics · FastAPI · MongoDB · Live dashboard

---

## Overview

Store Intelligence System transforms raw CCTV footage into actionable retail
intelligence. It detects customers using YOLOv8, tracks their movement frame-by-frame,
assigns them to virtual store zones, and streams analytics events to a MongoDB
backend. A modern glassmorphism dashboard gives store managers live KPIs, zone heatmaps,
crowd alerts, and sales data — all refreshing every 5 seconds.

Built as a hackathon-ready MVP that mirrors enterprise retail analytics platforms.

---

## System Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                        CCTV Camera Feeds                            │
│             CAM_1.mp4  ·  CAM_3.mp4  ·  CAM_4.mp4                  │
└──────────────────────────┬──────────────────────────────────────────┘
                           │  OpenCV frame reader
                           ▼
┌──────────────────────────────────────────────────────────────────┐
│                    Detection Pipeline                            │
│  detector.py  →  YOLOv8 (person class)  →  tracker.py (IoU)     │
│                           │                                      │
│                      zones.py  ──► zone assignment               │
└──────────────────────────┬───────────────────────────────────────┘
                           │  async events / alerts
                           ▼
┌──────────────────────────────────────────────────────────────────┐
│                       MongoDB                                    │
│        events collection  ·  alerts collection                   │
└──────────────────────────┬───────────────────────────────────────┘
                           │  Motor async driver
                           ▼
┌──────────────────────────────────────────────────────────────────┐
│                    FastAPI Backend                               │
│   GET /events  ·  GET /analytics/live  ·  GET /zones             │
│   GET /alerts  ·  POST /events  ·  POST /alerts                  │
└──────────────────────────┬───────────────────────────────────────┘
                           │  JSON REST APIs (polled every 5 s)
                           ▼
┌──────────────────────────────────────────────────────────────────┐
│                  Dashboard (frontend/)                           │
│   index.html  ·  style.css  ·  script.js  ·  Chart.js           │
│                                                                  │
│   KPI cards  ·  Hourly traffic chart  ·  Category donut chart   │
│   Zone heatmap (floorplan)  ·  Events table  ·  Alert feed      │
└──────────────────────────────────────────────────────────────────┘
```

### Key design decisions

| Decision | Rationale |
|---|---|
| YOLOv8n (nano) | Fast enough for real-time on CPU; swap to YOLOv8s/m for accuracy |
| IoU tracker (no deep-ID) | Zero extra model weight; suitable for single-camera MVP |
| Motor async MongoDB | Non-blocking event writes in the FastAPI event loop |
| Demo/in-memory fallback | Dashboard works without MongoDB for quick demos |
| Fractional zone coords | Zones scale automatically to any camera resolution |

---

## Project Structure

```
store-intelligence-system/
│
├── backend/
│   ├── __init__.py
│   ├── app.py          # FastAPI entry point, CORS, static files
│   ├── database.py     # MongoDB connection + in-memory fallback
│   └── routes.py       # All API endpoint handlers
│
├── detection/
│   ├── __init__.py
│   ├── detector.py     # CCTV video loop + YOLOv8 + anomaly detection
│   ├── tracker.py      # IoU-based multi-person tracker
│   └── zones.py        # Virtual zone definitions & helpers
│
├── frontend/
│   ├── index.html      # Dashboard markup
│   ├── style.css       # Dark glassmorphism design system
│   └── script.js       # Chart.js, polling, rendering
│
├── videos/             # Place CCTV .mp4 files here (not committed)
├── screenshots/        # Demo screenshots (not committed)
│
├── requirements.txt
├── .gitignore
└── README.md
```

---

## Setup & Running

### Prerequisites
- Python 3.10+
- MongoDB (optional – falls back to in-memory demo mode)
- Node.js not required (all JS via CDN)

### 1 · Clone & install

```bash
git clone https://github.com/your-org/store-intelligence-system.git
cd store-intelligence-system
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

### 2 · Add your CCTV videos

```bash
cp /path/to/CAM_1.mp4 videos/
cp /path/to/CAM_3.mp4 videos/
cp /path/to/CAM_4.mp4 videos/
```

### 3 · Start MongoDB (optional)

```bash
mongod --dbpath ./data
```

If MongoDB is not running, the system automatically switches to demo mode
(all data is simulated in memory).

### 4 · Start the API server

```bash
uvicorn backend.app:app --reload --host 0.0.0.0 --port 8000
```

Dashboard is now live at **http://localhost:8000**

### 5 · Start the detection pipeline (separate terminal)

```bash
python -m detection.detector --source videos/CAM_1.mp4 --display
```

Options:

| Flag | Description |
|---|---|
| `--source` | Path to video file or camera index (`0` for webcam) |
| `--model` | YOLOv8 weights file (default `yolov8n.pt`, auto-downloaded) |
| `--display` | Open annotated OpenCV window (requires GUI) |

---

## API Reference

All endpoints return JSON.

### `GET /analytics/live`
Live KPI snapshot including visitor count, zone stats, hourly traffic, conversion rate, and revenue.

### `GET /events?limit=50&event_type=zone_entry`
Paginated event log. Filter by `event_type` (`zone_entry`, `zone_exit`, `crowd_detection`, etc.).

### `GET /zones`
Zone metadata with live occupancy, capacity, utilisation %, and status (`clear` / `moderate` / `busy` / `critical`).

### `GET /alerts`
Active anomaly alerts ordered by recency.

### `POST /events`
Ingest a custom event (used by the detection pipeline).

```json
{
  "event_type": "zone_entry",
  "person_id": 42,
  "zone": "billing",
  "timestamp": "2026-05-30T10:20:00"
}
```

### `POST /alerts`
Ingest a custom alert.

---

## Anomaly Detection Rules

| Rule | Trigger | Severity |
|---|---|---|
| Store-wide crowd spike | ≥ 10 persons on screen | High |
| Zone overcrowded | Occupancy ≥ 90% of capacity | High |
| Loitering | Same person in same zone ≥ 5 min | Medium |
| Billing long wait | Person in billing zone ≥ 3 min | High |

---

## Screenshots

_Place demo screenshots in `/screenshots` and link them here._

---

## Production Readiness

### Multi-camera support
Run multiple `detector.py` processes in parallel, one per camera:
```bash
python -m detection.detector --source videos/CAM_1.mp4 &
python -m detection.detector --source videos/CAM_3.mp4 &
python -m detection.detector --source videos/CAM_4.mp4 &
```

### Docker deployment

```dockerfile
FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
CMD ["uvicorn", "backend.app:app", "--host", "0.0.0.0", "--port", "8000"]
```

```bash
docker build -t store-iq .
docker run -p 8000:8000 store-iq
```

### WebSocket streaming
Replace the 5-second polling loop in `script.js` with a WebSocket connection
to a FastAPI `@app.websocket("/ws/live")` endpoint that pushes updates on every
new detection event.

### Kafka integration
Replace `await insert_event(ev)` calls in `detector.py` with a Kafka producer:
```python
producer.send("store.events", value=json.dumps(ev).encode())
```
A separate consumer writes events to MongoDB, enabling fan-out to multiple
analytics consumers.

### Cloud deployment
- **MongoDB Atlas** – swap `MONGO_URL` env var for Atlas connection string
- **AWS / GCP** – containerise with Docker and deploy to ECS / Cloud Run
- **GPU inference** – set `device=0` in `YOLO()` constructor for CUDA acceleration

---

## Future Improvements

- **Re-ID** – replace IoU tracker with OSNet for cross-camera person matching
- **Heatmaps** – accumulate presence bitmaps per zone and render as colour overlays
- **Gender / age estimation** – demographic analytics per zone
- **Product interaction detection** – detect when a customer touches shelving
- **Salesforce/POS integration** – join CCTV events with actual transaction data
- **Mobile alert push** – Firebase Cloud Messaging for manager notifications
- **Historical analytics** – daily/weekly aggregation views in the dashboard

---

## Data Source

Sales data seeded from `Brigade_Bangalore_10_April_26.csv` (101 transactions,
10 April 2026, store ST1008, Brigade Road, Bangalore).  GMV ≈ ₹48,320.
Top categories: Makeup (38%), Skin Care (27%), Bath & Body (15%).

---

## License

MIT – free to use, modify, and deploy.
