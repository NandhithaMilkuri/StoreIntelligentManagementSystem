"""
CCTV video processing pipeline.

Reads video frame-by-frame, runs YOLOv8 person detection, tracks customers,
assigns zone membership, generates analytics events, and detects anomalies.

Usage
-----
    python -m detection.detector --source videos/CAM_1.mp4

Or import and call process_video() programmatically.
"""

from __future__ import annotations
import argparse
import asyncio
import logging
import time
from pathlib import Path
from typing import Optional

import cv2

logger = logging.getLogger(__name__)

# ── Try importing heavy deps (graceful fallback for CI/docs builds) ────────────
try:
    from ultralytics import YOLO
    YOLO_AVAILABLE = True
except ImportError:
    YOLO_AVAILABLE = False
    logger.warning("ultralytics not installed – running in MOCK detection mode.")

from detection.tracker import PersonTracker
from detection.zones import ZONE_DEFINITIONS, get_zone_for_point, pixel_coords

# ── Anomaly thresholds ────────────────────────────────────────────────────────
CROWD_THRESHOLD = 10            # total persons on screen
ZONE_CROWD_FACTOR = 0.90        # fraction of zone capacity → crowd alert
LOITER_SECONDS = 5 * 60         # 5 minutes in one zone → loitering alert
BILLING_WAIT_SECONDS = 3 * 60   # 3 minutes in billing → long-wait alert

# ── Drawing helpers ───────────────────────────────────────────────────────────

def _draw_zones(frame, frame_w: int, frame_h: int) -> None:
    overlay = frame.copy()
    for zone_name, meta in ZONE_DEFINITIONS.items():
        x1, y1, x2, y2 = pixel_coords(zone_name, frame_w, frame_h)
        color = meta["color"]
        cv2.rectangle(overlay, (x1, y1), (x2, y2), color, -1)
        cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
        cv2.putText(frame, meta["display_name"],
                    (x1 + 6, y1 + 20), cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1)
    cv2.addWeighted(overlay, 0.08, frame, 0.92, 0, frame)


def _draw_track(frame, track, frame_w: int, frame_h: int) -> None:
    x1, y1, x2, y2 = (int(v) for v in track.bbox)
    color = (0, 220, 120)
    cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
    label = f"#{track.person_id}  {track.confidence:.0%}  {track.zone}"
    cv2.putText(frame, label, (x1, y1 - 6), cv2.FONT_HERSHEY_SIMPLEX, 0.45, color, 1)


def _draw_hud(frame, total: int, zone_occ: dict, fps: float) -> None:
    h, w = frame.shape[:2]
    cv2.rectangle(frame, (0, 0), (320, 26), (20, 20, 20), -1)
    cv2.putText(frame, f"Persons: {total}   FPS: {fps:.1f}",
                (6, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (200, 255, 200), 1)
    y = 50
    for zone, cnt in zone_occ.items():
        cv2.putText(frame, f"{zone}: {cnt}",
                    (6, y), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (180, 180, 255), 1)
        y += 18


# ── Event generators ─────────────────────────────────────────────────────────

def _make_event(event_type: str, person_id: int, zone: str, extra: dict | None = None) -> dict:
    from datetime import datetime
    ev = {
        "event_type": event_type,
        "person_id": person_id,
        "zone": zone,
        "timestamp": datetime.utcnow().isoformat(),
    }
    if extra:
        ev.update(extra)
    return ev


def _make_alert(alert_type: str, zone: str, message: str, severity: str = "medium") -> dict:
    from datetime import datetime
    return {
        "alert_type": alert_type,
        "zone": zone,
        "message": message,
        "severity": severity,
        "timestamp": datetime.utcnow().isoformat(),
    }


# ── Main pipeline ─────────────────────────────────────────────────────────────

async def process_video(
    source: str | int,
    model_path: str = "yolov8n.pt",
    display: bool = False,
    shared_state: Optional[dict] = None,
) -> None:
    """
    Main detection loop.

    Parameters
    ----------
    source       : path to video file or camera index (0, 1, …)
    model_path   : YOLOv8 weights file (auto-downloaded on first use)
    display      : show annotated window (requires GUI)
    shared_state : mutable dict shared with the FastAPI app
    """
    from backend.database import insert_event, insert_alert

    # ── Load model ────────────────────────────────────────────────────────────
    model = None
    if YOLO_AVAILABLE:
        logger.info(f"Loading YOLOv8 model: {model_path}")
        model = YOLO(model_path)

    # ── Open video ────────────────────────────────────────────────────────────
    cap = cv2.VideoCapture(source)
    if not cap.isOpened():
        logger.error(f"Cannot open video source: {source}")
        return

    frame_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    frame_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    logger.info(f"Video opened: {source}  ({frame_w}×{frame_h})")

    tracker = PersonTracker()
    prev_zones: dict[int, str] = {}   # person_id → last zone
    last_alert_times: dict[str, float] = {}  # alert_type → epoch
    total_unique_visitors: set[int] = set()
    frame_count = 0
    fps_timer = time.time()

    while True:
        ret, frame = cap.read()
        if not ret:
            # Loop video for demo
            cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            continue

        frame_count += 1
        elapsed = time.time() - fps_timer
        fps = frame_count / elapsed if elapsed > 0 else 0

        # ── Detection ─────────────────────────────────────────────────────────
        detections = []
        if model:
            results = model(frame, classes=[0], verbose=False)   # class 0 = person
            for r in results:
                for box in r.boxes:
                    x1, y1, x2, y2 = box.xyxy[0].tolist()
                    conf = float(box.conf[0])
                    if conf < 0.4:
                        continue
                    # Normalised centre for zone mapping
                    cx_n = ((x1 + x2) / 2) / frame_w
                    cy_n = ((y1 + y2) / 2) / frame_h
                    zone = get_zone_for_point(cx_n, cy_n)
                    detections.append(((x1, y1, x2, y2), conf, zone))
        else:
            # Mock detection for environments without GPU/camera
            import random
            for _ in range(random.randint(2, 6)):
                x1 = random.uniform(0, frame_w * 0.8)
                y1 = random.uniform(0, frame_h * 0.8)
                x2, y2 = x1 + 60, y1 + 150
                conf = random.uniform(0.5, 0.95)
                cx_n, cy_n = ((x1 + x2) / 2) / frame_w, ((y1 + y2) / 2) / frame_h
                zone = get_zone_for_point(cx_n, cy_n)
                detections.append(((x1, y1, x2, y2), conf, zone))

        # ── Tracking ──────────────────────────────────────────────────────────
        active_tracks, new_tracks, lost_tracks = tracker.update(detections)
        zone_occ = tracker.get_zone_occupancy()

        # Register new visitors
        for t in new_tracks:
            total_unique_visitors.add(t.person_id)
            ev = _make_event("zone_entry", t.person_id, t.zone)
            await insert_event(ev)
            prev_zones[t.person_id] = t.zone

        # Zone-change events
        for t in active_tracks:
            old_zone = prev_zones.get(t.person_id)
            if old_zone and old_zone != t.zone:
                await insert_event(_make_event("zone_exit", t.person_id, old_zone))
                await insert_event(_make_event("zone_entry", t.person_id, t.zone))
            prev_zones[t.person_id] = t.zone

        # Lost-track exit events
        for t in lost_tracks:
            await insert_event(_make_event("zone_exit", t.person_id, t.zone,
                                           {"dwell_seconds": round(t.dwell_seconds)}))
            prev_zones.pop(t.person_id, None)

        # ── Anomaly detection ─────────────────────────────────────────────────
        now = time.time()

        # Global crowd spike
        total_on_screen = len(active_tracks)
        if total_on_screen >= CROWD_THRESHOLD:
            if now - last_alert_times.get("crowd_global", 0) > 30:
                alert = _make_alert("crowd_density", "store",
                                    f"Store-wide crowd spike: {total_on_screen} persons detected",
                                    severity="high")
                await insert_alert(alert)
                last_alert_times["crowd_global"] = now

        # Per-zone crowd
        for zone_name, meta in ZONE_DEFINITIONS.items():
            occ = zone_occ.get(zone_name, 0)
            threshold = meta["capacity"] * meta["alert_thresholds"]["critical"]
            key = f"crowd_{zone_name}"
            if occ >= threshold and now - last_alert_times.get(key, 0) > 60:
                alert = _make_alert("crowd_density", zone_name,
                                    f"{meta['display_name']} overcrowded ({occ}/{meta['capacity']})",
                                    severity="high")
                await insert_alert(alert)
                last_alert_times[key] = now

        # Loitering / long billing wait
        for t in active_tracks:
            if t.dwell_seconds > LOITER_SECONDS:
                key = f"loiter_{t.person_id}"
                if now - last_alert_times.get(key, 0) > 120:
                    alert = _make_alert("loitering", t.zone,
                                        f"Person #{t.person_id} stationary for {int(t.dwell_seconds // 60)} min",
                                        severity="medium")
                    await insert_alert(alert)
                    last_alert_times[key] = now

            if t.zone == "billing" and t.dwell_seconds > BILLING_WAIT_SECONDS:
                key = f"billing_wait_{t.person_id}"
                if now - last_alert_times.get(key, 0) > 120:
                    alert = _make_alert("long_wait", "billing",
                                        f"Person #{t.person_id} waiting {int(t.dwell_seconds // 60)} min at billing",
                                        severity="high")
                    await insert_alert(alert)
                    last_alert_times[key] = now

        # ── Update shared state ───────────────────────────────────────────────
        if shared_state is not None:
            shared_state["total_visitors"] = len(total_unique_visitors)
            shared_state["active_customers"] = total_on_screen
            shared_state["crowd_alerts"] = sum(
                1 for t in active_tracks if t.zone == "billing"
            )
            dwell_times = [t.dwell_seconds for t in active_tracks]
            shared_state["avg_dwell_seconds"] = (
                int(sum(dwell_times) / len(dwell_times)) if dwell_times else 0
            )

        # ── Rendering ─────────────────────────────────────────────────────────
        if display:
            _draw_zones(frame, frame_w, frame_h)
            for t in active_tracks:
                _draw_track(frame, t, frame_w, frame_h)
            _draw_hud(frame, total_on_screen, zone_occ, fps)
            cv2.imshow("Store Intelligence – Live Feed", frame)
            if cv2.waitKey(1) & 0xFF == ord("q"):
                break

        await asyncio.sleep(0)   # yield to event loop

    cap.release()
    if display:
        cv2.destroyAllWindows()


# ── CLI entry point ───────────────────────────────────────────────────────────

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Store Intelligence Detector")
    parser.add_argument("--source", default="videos/CAM_1.mp4",
                        help="Path to video file or camera index")
    parser.add_argument("--model", default="yolov8n.pt", help="YOLOv8 weights")
    parser.add_argument("--display", action="store_true", help="Show annotated video")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO)
    asyncio.run(process_video(args.source, args.model, args.display))
